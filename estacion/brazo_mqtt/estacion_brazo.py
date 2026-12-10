"""Estación del equipo 05 para un JetCobot: escucha al carrito por MQTT y mueve el brazo.

Corre en el JupyterLab de cada brazo (una estación por brazo). Hace lo mismo que el supervisor del
curso, que todavía no se publicó, y que el simulador de estaciones de `herramientas/carrera_laptop.py`
(probado contra Race Control):

  1. Se suscribe a granprix/estacion/<N>/solicitud y publica su estado (retenido) cada 1 s.
  2. Al llegar una solicitud valida la pose que manda el carrito (<= 4 cm y <= 6°) y que no esté
     ya cambiando. Si no cumple: resultado ok=False (el carrito reintenta).
  3. Publica CAMBIANDO y llama a `cambio(pieza_trae, pose)`, la función del brazo (Sergio).
  4. Al terminar publica el resultado ok=True con la pieza que dejó, y vuelve a LIBRE.
     Si la función lanza un error: resultado ok=False y estado LIBRE.

`cambio` recibe pieza_trae (None, "A", "B" o "C": lo que el carrito trae en la cuna) y la pose
(dx, dy en m y dth en grados del carrito respecto a la cruz). Tiene que dejar en la cuna la pieza
siguiente (E1 deja A, E2 cambia A por B, E3 cambia B por C, E4 retira C) y devolver cuando el brazo
ya está fuera del camino del carrito.

Uso en una celda del notebook del brazo (después de las celdas de Sergio que definen mc, etc.):

    import sys; sys.path.insert(0, "/home/jetson/eq05")        # donde se copió este archivo
    from estacion_brazo import Estacion
    est = Estacion(n=1, broker="IP_DEL_BROKER", cambio=mi_cambio)   # mi_cambio: función de Sergio
    est.iniciar()          # corre en segundo plano; el notebook sigue libre
    est.estado()           # qué está haciendo
    est.detener()

Prueba sin mover el brazo: `Estacion(n=1, broker=..., cambio=None, simular=5.0)` responde ok tras
5 s sin tocar el brazo. Requiere paho-mqtt (1.x o 2.x).
"""
import json
import math
import threading
import time

V = 1
TOL_CM, TOL_GRADOS = 4.0, 6.0
# Hora de la laptop (Race Control), cada 1 s: la publica herramientas/hora_mqtt.py. 10 dic: el reloj
# del brazo 1 estaba 2 h 10 min atrasado, y Race Control solo cuenta los pits dentro de la vuelta.
T_HORA = "eq05/hora"
DEJA = {None: "A", "A": "B", "B": "C", "C": None}


def t_estacion(n, canal):
    return f"granprix/estacion/{n}/{canal}"


class LogicaEstacion:
    """Las reglas, sin red ni brazo (se prueban en tests/test_estacion_brazo.py)."""

    def __init__(self, n, equipos=None, tol_cm=TOL_CM, tol_grados=TOL_GRADOS):
        self.n, self.equipos = n, equipos
        self.tol_cm, self.tol_grados = tol_cm, tol_grados
        self.estado = "LIBRE"
        self.desfase = 0.0                   # s: hora de la laptop - hora de este brazo
        self.historial = []                  # (ts, equipo, pieza_trae, ok, motivo)

    def ahora(self):
        return time.time() + self.desfase

    def mensaje_estado(self, ts=None):
        return {"v": V, "ts": self.ahora() if ts is None else ts, "estado": self.estado}

    def revisar(self, s):
        """Solicitud recibida -> (aceptada, motivo, datos). No cambia el estado."""
        try:
            equipo, dock, p = s["equipo"], s["dock"], s["pose"]
            dx, dy, dth = float(p["dx"]), float(p["dy"]), float(p["dth"])
        except (KeyError, TypeError, ValueError):
            return False, "solicitud mal formada", None
        datos = {"equipo": equipo, "pieza_trae": s.get("pieza_trae"), "pose": (dx, dy, dth)}
        if dock != self.n:
            return False, f"dock {dock} no es esta estación ({self.n})", datos
        if self.equipos and equipo not in self.equipos:
            return False, f"equipo {equipo} no está en esta prueba", datos
        if self.estado == "CAMBIANDO":
            return False, "ya está cambiando", datos
        e_cm, e_g = math.hypot(dx, dy) * 100, abs(dth)
        if not (math.isfinite(e_cm) and math.isfinite(e_g)) or e_cm > self.tol_cm or e_g > self.tol_grados:
            return False, f"pose fuera de tolerancia ({e_cm:.1f} cm, {e_g:.1f}°)", datos
        if datos["pieza_trae"] not in DEJA:
            return False, f"pieza_trae desconocida: {datos['pieza_trae']!r}", datos
        return True, f"ok ({e_cm:.1f} cm, {e_g:.1f}°)", datos

    def resultado(self, equipo, ok, pieza_dejo=None, t_cambio=None, ts=None):
        m = {"v": V, "ts": self.ahora() if ts is None else ts, "equipo": equipo, "ok": bool(ok)}
        if ok:
            m.update(pieza_dejo=pieza_dejo, t_cambio=None if t_cambio is None else round(t_cambio, 2))
        return m


def _cliente(identificador, usuario=None, clave=None):
    import paho.mqtt.client as mqtt
    try:
        cl = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=identificador)
    except AttributeError:                    # paho-mqtt 1.x
        cl = mqtt.Client(client_id=identificador)
    if usuario:
        cl.username_pw_set(usuario, clave)
    cl.reconnect_delay_set(0.5, 2.0)
    return cl


class Estacion:
    """Estación N con su brazo. `cambio(pieza_trae, pose)` mueve el brazo; `simular` (s) la reemplaza."""

    def __init__(self, n, broker, cambio=None, puerto=1883, equipos=(5,), simular=None,
                 usuario=None, clave=None, log=print):
        if cambio is None and simular is None:
            raise ValueError("falta la función del brazo (cambio) o simular=segundos")
        self.L = LogicaEstacion(n, equipos=list(equipos) if equipos else None)
        self.n, self.broker, self.puerto = n, broker, puerto
        self.cambio, self.simular, self.log = cambio, simular, log
        self.cl = _cliente(f"estacion{n}-eq05-{int(time.time())}", usuario, clave)
        self.cl.will_set(t_estacion(n, "estado"), json.dumps({"v": V, "ts": 0, "estado": "OFFLINE"}),
                         qos=1, retain=True)
        self.cl.on_connect = self._conectado
        self.cl.on_message = self._mensaje
        self._vivo = threading.Event()
        self._lock = threading.Lock()
        self.conectado = False

    # ------------------------------------------------------------ ciclo
    def iniciar(self):
        self._vivo.set()
        self.cl.connect_async(self.broker, self.puerto, keepalive=5)
        self.cl.loop_start()
        threading.Thread(target=self._latidos, daemon=True).start()
        self.log(f"E{self.n}: conectando a {self.broker}:{self.puerto} "
                 f"({'SIMULADO ' + str(self.simular) + ' s' if self.cambio is None else 'BRAZO REAL'})")

    def detener(self):
        self._vivo.clear()
        self._publicar_estado("OFFLINE")
        time.sleep(0.3)
        self.cl.loop_stop()
        self.cl.disconnect()

    def estado(self):
        return {"estacion": self.n, "conectado": self.conectado, "estado": self.L.estado, "desfase_reloj": round(self.L.desfase, 1),
                "ultimos": self.L.historial[-5:]}

    # ------------------------------------------------------------ MQTT
    def _conectado(self, cl, *_a):
        self.conectado = True
        cl.subscribe(t_estacion(self.n, "solicitud"), qos=1)
        cl.subscribe(T_HORA)
        self._publicar_estado(self.L.estado)
        self.log(f"E{self.n}: conectado, escuchando {t_estacion(self.n, 'solicitud')}")

    def _publicar_estado(self, estado):
        self.L.estado = estado
        self.cl.publish(t_estacion(self.n, "estado"), json.dumps(self.L.mensaje_estado()), qos=1, retain=True)

    def _latidos(self):
        while self._vivo.is_set():
            if self.conectado:
                self._publicar_estado(self.L.estado)
            time.sleep(1.0)

    def _poner_en_hora(self, payload):
        try:
            d = float(json.loads(payload)["ts"]) - time.time()
        except (ValueError, KeyError, TypeError):
            return
        if abs(d - self.L.desfase) > 0.5:
            self.log(f"E{self.n}: reloj corregido {d:+.1f} s")
        self.L.desfase = d

    def _mensaje(self, _cl, _u, m):
        if getattr(m, "topic", None) == T_HORA:
            self._poner_en_hora(m.payload)
            return
        if getattr(m, "topic", t_estacion(self.n, "solicitud")) != t_estacion(self.n, "solicitud"):
            return                                       # solo las solicitudes de esta estación
        try:
            s = json.loads(m.payload)
        except ValueError:
            self.log(f"E{self.n}: mensaje inválido ignorado")
            return
        with self._lock:
            ok, motivo, datos = self.L.revisar(s if isinstance(s, dict) else {})
            if not ok:
                self.log(f"E{self.n}: RECHAZO: {motivo} | {str(m.payload)[:120]}")
                if datos:
                    self.L.historial.append((time.time(), datos["equipo"], datos["pieza_trae"], False, motivo))
                    self.cl.publish(t_estacion(self.n, "resultado"),
                                    json.dumps(self.L.resultado(datos["equipo"], False)), qos=1)
                return
            self._publicar_estado("CAMBIANDO")
        self.log(f"E{self.n}: CAMBIANDO {motivo}, trae {datos['pieza_trae']}")
        threading.Thread(target=self._hacer_cambio, args=(datos,), daemon=True).start()

    def _hacer_cambio(self, d):
        t0 = time.time()
        try:
            if self.cambio is None:
                time.sleep(self.simular)
            else:
                self.cambio(d["pieza_trae"], d["pose"])
            ok, motivo = True, "ok"
        except Exception as e:                          # el brazo falló: el carrito reintenta
            ok, motivo = False, f"error del brazo: {e!r}"
        dt = time.time() - t0
        deja = DEJA[d["pieza_trae"]] if ok else None
        with self._lock:
            self.cl.publish(t_estacion(self.n, "resultado"),
                            json.dumps(self.L.resultado(d["equipo"], ok, deja, dt)), qos=1)
            self.L.historial.append((time.time(), d["equipo"], d["pieza_trae"], ok, motivo))
            self._publicar_estado("LIBRE")
        self.log(f"E{self.n}: {'LISTO' if ok else 'FALLÓ'} en {dt:.1f} s ({motivo}), dejó {deja}")
