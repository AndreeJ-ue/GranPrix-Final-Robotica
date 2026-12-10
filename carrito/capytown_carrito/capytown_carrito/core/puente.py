"""Lógica del puente ROS <-> MQTT, sin rclpy ni cliente MQTT: se prueba con mensajes en bruto.

El nodo `puente_web` solo conecta esto con paho-mqtt y con ROS. Lo que decide vive aquí:

- Qué llega del broker y a qué tópico ROS va (entrante). Lo inválido se descarta y se cuenta.
- Qué sale del piloto y a qué tópico MQTT va (saliente). Solo nuestro equipo y docks 1..4.
- La telemetría a 5 Hz: Race Control nos marca OFFLINE si pasan 3 s sin ella.
- El enlace para el vigilante. Estar "conectado" según la librería no basta: si el broker se
  cuelga, paho tarda varios segundos en notarlo. Por eso el nodo manda una sonda QoS 1 a
  `granprix/eqNN/conexion` varias veces por segundo y el enlace vale solo si el broker la
  confirmó (PUBACK) hace menos de `ack_max`. Así el carrito frena en menos de 1,5 s.
- Las órdenes del tablero: toda acción salvo "iniciar" es una intervención y se publica como
  evento (subtipo "web", o el que se elija al declarar).
"""
import json
import re
from collections import deque
from typing import Deque, Dict, List, Optional, Tuple

from . import contrato

ORDENES = ("iniciar", "estop", "reanudar", "reset_carrito", "reiniciar_vuelta")
COMANDOS = ORDENES + ("declarar",)

_ESTACION = re.compile(rf"^{contrato.RAIZ}/estacion/([1-4])/(estado|resultado|turno)$")

Ros = Tuple[str, str]                 # (tópico ROS, String.data)
Mqtt = Tuple[str, str, int, bool]     # (tópico, payload, qos, retenido)


def t_conexion(equipo: int) -> str:
    """Sonda del enlace y Last Will. Race Control no lo lee; el usuario carritoNN puede escribirlo."""
    return f"{contrato.RAIZ}/eq{equipo:02d}/conexion"


class SondaEnlace:
    """Sondas QoS 1 en vuelo: dice si el BROKER contestó alguna.

    No sirve contar `on_publish` de paho: con QoS 0 (la telemetría) se dispara al escribir en el
    socket, sin que el broker conteste. Con el broker mudo o el Wi-Fi caído sin cierre de conexión,
    la telemetría mantenía el enlace "OK" hasta que vencía el keepalive: el carrito tardaba ~10 s en
    frenar (medido el 10 dic). Aquí solo cuentan las sondas, y `is_published()` de un mensaje QoS 1
    es True únicamente cuando llegó su PUBACK.
    """

    def __init__(self, maximo: int = 50):
        self.en_vuelo: deque = deque(maxlen=maximo)

    def enviada(self, info):
        """`info` es lo que devuelve `cliente.publish(..., qos=1)`."""
        self.en_vuelo.append(info)

    def confirmada(self) -> bool:
        """True si llegó el PUBACK de al menos una sonda desde la última consulta."""
        quedan, llego = [], False
        for info in self.en_vuelo:
            try:
                ok = info.is_published()
            except (RuntimeError, ValueError):     # no se pudo enviar (sin conexión o cola llena)
                continue
            if ok:
                llego = True
            else:
                quedan.append(info)
        self.en_vuelo.clear()
        self.en_vuelo.extend(quedan)
        return llego


class LogicaPuente:
    def __init__(self, equipo: int, ack_max: float = 1.0, piloto_max: float = 2.0, leer_turno_estacion: bool = False,
                 modo: str = "carrera"):
        self.equipo = equipo
        self.modo = modo                          # "carrera" (MQTT), "banco" (sin MQTT) o "demo" (laptop)
        # granprix/estacion/+/turno: el ACL actual del curso NO lo deja leer al carrito. Activar
        # solo si el profe lo habilita (resuelve la ambigüedad de ESPERANDO con 5 equipos)
        self.leer_turno_estacion = leer_turno_estacion
        self.ack_max = ack_max
        self.piloto_max = piloto_max
        self.conectado = False
        self.t_ack: Optional[float] = None
        self.carrera: Optional[dict] = None
        self.bandera = "verde"
        self.turno: Optional[dict] = None
        self.estaciones: Dict[int, str] = {}
        self.resultados: List[dict] = []          # nuestros, con "n"
        self.solicitudes: List[dict] = []
        self.vueltas: List[dict] = []
        self.eventos: List[dict] = []
        self.intervenciones: List[dict] = []
        self.resumen: Optional[dict] = None       # /carrito/estado del piloto
        self.t_resumen: Optional[float] = None
        self.invalidos = 0
        self.recibidos = 0
        # para el tablero (sección 8 del reto); no van a MQTT
        self.pits: List[dict] = []                # filas de /carrito/pit (pits.csv)
        self.v_w: Optional[Tuple[float, float]] = None
        self.bateria_v: Optional[float] = None
        self.motivo_vigilante: Optional[str] = None
        self.vision: Optional[dict] = None        # /tag/estado de vision_tag (fps, ms, descartes)
        self.latencias: Deque[float] = deque(maxlen=30)   # s de la foto a la llegada de /tag/pose
        self.muestras: Dict[str, Deque[float]] = {}       # hora de llegada por tópico, para los Hz

    # ------------------------------------------------------------ conexión
    def suscripciones(self) -> List[Tuple[str, int]]:
        subs = contrato.suscripciones(self.equipo)
        if self.leer_turno_estacion:
            subs = subs + [(f"{contrato.RAIZ}/estacion/+/turno", 1)]
        return subs

    def will(self) -> Mqtt:
        return t_conexion(self.equipo), contrato.a_json({"v": contrato.V, "ts": 0, "estado": "OFFLINE"}), 1, True

    def al_conectar(self, ahora: float) -> List[Mqtt]:
        self.conectado, self.t_ack = True, ahora
        return [(t_conexion(self.equipo), contrato.a_json({"v": contrato.V, "ts": ahora, "estado": "ONLINE"}), 1, True)]

    def al_desconectar(self):
        self.conectado, self.t_ack = False, None

    def sonda(self, ahora: float) -> Mqtt:
        return t_conexion(self.equipo), contrato.a_json({"v": contrato.V, "ts": ahora, "estado": "ONLINE"}), 1, False

    def ack(self, ahora: float):
        self.t_ack = ahora

    def enlace_ok(self, ahora: float) -> bool:
        return self.conectado and self.t_ack is not None and ahora - self.t_ack <= self.ack_max

    # ------------------------------------------------------------ broker -> ROS
    def entrante(self, topico: str, payload) -> List[Ros]:
        self.recibidos += 1
        msg = contrato.leer(payload)
        if topico == contrato.t_estado_carrera():
            if msg is None or "fase" not in msg:
                return self._invalido()
            self.carrera = msg
            return [("/granprix/estado", json.dumps(msg))]
        if topico == contrato.t_bandera():
            color = (msg or {}).get("bandera") if msg is not None else None
            if color is None:                                  # por si llega como texto plano
                texto = payload.decode() if isinstance(payload, (bytes, bytearray)) else str(payload)
                color = texto.strip().strip('"').lower()
            if color not in ("verde", "roja"):
                return self._invalido()
            self.bandera = color
            return [("/granprix/bandera", color)]
        if topico == contrato.t_turno(self.equipo):
            if msg is None or "autorizado" not in msg:
                return self._invalido()
            self.turno = msg
            return [("/granprix/turno", json.dumps(msg))]
        m = _ESTACION.match(topico)
        if m:
            n, canal = int(m.group(1)), m.group(2)
            if msg is None:
                return self._invalido()
            if canal == "turno":
                if not self.leer_turno_estacion or "equipo" not in msg:
                    return [] if not self.leer_turno_estacion else self._invalido()
                return [("/estacion/turno", json.dumps({"n": n, "msg": msg}))]
            if canal == "estado":
                if msg.get("estado") not in contrato.ESTADOS_ESTACION:
                    return self._invalido()
                self.estaciones[n] = msg["estado"]
                return [("/estacion/estado", json.dumps({"n": n, "msg": msg}))]
            if "ok" not in msg or "equipo" not in msg:
                return self._invalido()
            if not contrato.resultado_es_nuestro(msg, self.equipo):
                return []                                      # resultado de otro equipo
            self.resultados.append({"n": n, **msg})
            return [("/estacion/resultado", json.dumps({"n": n, "msg": msg}))]
        return []                                              # otro tópico de granprix/carrera/#

    def _invalido(self) -> List[Ros]:
        self.invalidos += 1
        return []

    # ------------------------------------------------------------ ROS -> broker
    def saliente(self, canal: str, data: str) -> List[Mqtt]:
        """canal: "solicitud" | "evento" | "vuelta", data: el String JSON que publicó el piloto."""
        try:
            msg = json.loads(data)
        except ValueError:
            return []
        if not isinstance(msg, dict) or msg.get("equipo") != self.equipo:
            return []
        if canal == "solicitud":
            if msg.get("dock") not in (1, 2, 3, 4):
                return []
            self.solicitudes.append(msg)
            topico = contrato.t_estacion(msg["dock"], "solicitud")
        elif canal in ("evento", "vuelta"):
            (self.eventos if canal == "evento" else self.vueltas).append(msg)
            topico = contrato.t_carrito(self.equipo, canal)
        else:
            return []
        return [(topico, contrato.a_json(msg), contrato.QOS[canal], False)]

    def estado_piloto(self, data: str, ahora: float):
        try:
            self.resumen, self.t_resumen = json.loads(data), ahora
        except ValueError:
            pass

    def piloto_vivo(self, ahora: float) -> bool:
        return self.t_resumen is not None and ahora - self.t_resumen <= self.piloto_max

    def telemetria(self, ahora: float, bateria: Optional[float] = None, velocidad: Optional[float] = None) -> Mqtt:
        r = self.resumen if self.piloto_vivo(ahora) else None
        pose = (r or {}).get("pose")
        extra = {}
        if r:
            extra = {k: r.get(k) for k in ("estado", "dock", "vuelta", "cd", "ca", "reintentos")}
        msg = contrato.telemetria(self.equipo, *(pose or (None, None, None)), bateria=bateria,
                                  velocidad=velocidad, ts=ahora, piloto=r is not None, **extra)
        return contrato.t_carrito(self.equipo, "telemetria"), contrato.a_json(msg), contrato.QOS["telemetria"], False

    # ------------------------------------------------------------ tablero
    def comando(self, cmd: str, ahora: float, subtipo: str = "web") -> Tuple[List[Ros], List[Mqtt]]:
        """Orden del tablero. Devuelve (a /granprix/orden, al broker). ValueError si no existe."""
        if cmd not in COMANDOS:
            raise ValueError(f"comando {cmd!r} desconocido (válidos: {', '.join(COMANDOS)})")
        ros: List[Ros] = []
        if cmd in ORDENES:
            ros.append(("/granprix/orden", json.dumps({"cmd": cmd})))
        if cmd == "iniciar":
            return ros, []
        ev = contrato.intervencion(self.equipo, subtipo if cmd == "declarar" else "web", declarada=True, ts=ahora)
        self.intervenciones.append({**ev, "cmd": cmd})
        return ros, [(contrato.t_carrito(self.equipo, "evento"), contrato.a_json(ev), contrato.QOS["evento"], False)]

    # ------------------------------------------------------------ datos del carrito para el tablero
    def muestra(self, topico: str, ahora: float):
        """Llegada de un mensaje de `topico`: el tablero muestra su frecuencia (salud)."""
        q = self.muestras.setdefault(topico, deque(maxlen=200))
        q.append(ahora)

    def hz(self, topico: str, ahora: float, ventana: float = 2.0) -> float:
        q = [t for t in self.muestras.get(topico, ()) if ahora - t <= ventana]
        return round(len(q) / ventana, 1)

    def pit(self, data: str):
        try:
            fila = json.loads(data)
        except ValueError:
            return
        if isinstance(fila, dict) and fila.get("estacion") in (1, 2, 3, 4):
            self.pits.append(fila)

    def odometria(self, v: float, w: float, ahora: float):
        self.v_w = (round(v, 3), round(w, 3))
        self.muestra("odom", ahora)

    def bateria(self, crudo: float):
        """/battery del Yahboom: entero en décimas de voltio (73 -> 7,3 V). Unidad sin confirmar."""
        self.bateria_v = round(crudo / 10.0, 1) if crudo > 30 else round(float(crudo), 2)

    def vigilante(self, motivo: str):
        self.motivo_vigilante = (motivo or "").strip() or None

    def estado_vision(self, data: str, ahora: float):
        try:
            self.vision = json.loads(data)
        except ValueError:
            return
        self.muestra("vision", ahora)

    def tag(self, t_foto: float, ahora: float):
        self.muestra("tag", ahora)
        if t_foto > 0 and 0 <= ahora - t_foto < 5:
            self.latencias.append(ahora - t_foto)

    def desde_ros(self, topico: str, data: str, ahora: float):
        """Sin broker (con el `banco`): lo que Race Control y las estaciones simuladas publican en ROS."""
        try:
            m = json.loads(data) if topico != "/granprix/bandera" else data
        except ValueError:
            return
        if topico == "/granprix/estado" and isinstance(m, dict):
            self.carrera = m
        elif topico == "/granprix/turno" and isinstance(m, dict):
            self.turno = m
        elif topico == "/granprix/bandera":
            self.bandera = "roja" if str(m).strip().lower() == "roja" else "verde"
        elif topico in ("/estacion/estado", "/estacion/resultado") and isinstance(m, dict) and "n" in m:
            msg = m.get("msg") or {}
            if topico == "/estacion/estado" and msg.get("estado"):
                self.estaciones[int(m["n"])] = msg["estado"]
            elif topico == "/estacion/resultado" and contrato.resultado_es_nuestro(msg, self.equipo):
                self.resultados.append({"n": int(m["n"]), **msg})

    def registrar(self, canal: str, data: str):
        """Sin broker: guarda lo que el piloto publica (vuelta, evento, solicitud) para el tablero."""
        self.saliente(canal, data)

    # ------------------------------------------------------------ tablero
    def _vueltas_tablero(self):
        tiempos = [round(v["t_fin"] - v["t_inicio"], 2) for v in self.vueltas
                   if v.get("t_inicio") is not None and v.get("t_fin") is not None]
        mejor = min(tiempos) if tiempos else None
        ultima = tiempos[-1] if tiempos else None
        return {"tiempos": tiempos, "mejor": mejor, "ultima": ultima,
                "delta": None if ultima is None or mejor is None else round(ultima - mejor, 2)}

    def _sectores(self):
        """Sector E(n)->E(n+1) = llegada a la estación siguiente - llegada a la anterior (pit incluido).
        Color como la F1: morado = mejor del sector en la tanda; verde = mejoró su propio mejor
        cuando se marcó; amarillo = más lento."""
        filas: Dict[int, Dict[int, dict]] = {}
        for a, b in zip(self.pits, self.pits[1:]):
            if b["estacion"] != a["estacion"] % 4 + 1 or a.get("llegada") is None or b.get("llegada") is None:
                continue
            filas.setdefault(int(a["vuelta"]), {})[int(a["estacion"])] = {"t": round(b["llegada"] - a["llegada"], 2)}
        for s in (1, 2, 3, 4):
            mejor_hasta = None
            orden = [(v, filas[v][s]) for v in sorted(filas) if s in filas[v]]
            minimo = min((c["t"] for _, c in orden), default=None)
            for _, c in orden:
                if c["t"] == minimo:
                    c["color"] = "morado"
                elif mejor_hasta is None or c["t"] < mejor_hasta:
                    c["color"] = "verde"
                else:
                    c["color"] = "amarillo"
                mejor_hasta = c["t"] if mejor_hasta is None else min(mejor_hasta, c["t"])
        return [{"vuelta": v, "s": {str(k): filas[v][k] for k in sorted(filas[v])}} for v in sorted(filas)]

    def _estaciones_tablero(self, carrito: Optional[dict]):
        """Estado de cada estación como pide el reto: libre, acoplando, intercambiando, reintento, falla."""
        ultimo = {}
        for f in self.pits:
            ultimo[int(f["estacion"])] = f
        out = {}
        for n in (1, 2, 3, 4):
            rc = self.estaciones.get(n)
            estado = {"OFFLINE": "offline", "CAMBIANDO": "ocupada", "LISTA": "ocupada"}.get(rc, "libre")
            if carrito and carrito.get("dock") == n:
                e = carrito.get("estado")
                if e == "ACOPLANDO":
                    estado = "reintento" if carrito.get("reintentos") else "acoplando"
                elif e in ("ESPERANDO", "INTERCAMBIO"):
                    estado = "intercambiando"
                elif e == "FALLA":
                    estado = "falla"
                elif e == "EN_COLA":
                    estado = "en cola"
            f = ultimo.get(n)
            out[str(n)] = {"estado": estado, "rc": rc,
                           "pit": None if not f else {k: f.get(k) for k in (
                               "vuelta", "t_pit", "e_pos_antes", "e_ang_antes", "e_pos_despues", "e_ang_despues",
                               "reintentos", "pieza")}}
        return out

    def _bandera_tablero(self, carrito: Optional[dict]) -> str:
        """verde en carrera, amarilla en reintento o falla, roja con E-STOP o roja de Race Control,
        cuadros al terminar."""
        fase = (self.carrera or {}).get("fase")
        e = (carrito or {}).get("estado")
        if e == "FIN" or fase == "fin":
            return "cuadros"
        if self.bandera == "roja" or fase == "roja" or self.motivo_vigilante in ("estop", "bandera_roja"):
            return "roja"
        if e == "FALLA" or (e in ("ACOPLANDO", "ESPERANDO", "INTERCAMBIO") and (carrito or {}).get("reintentos")):
            return "amarilla"
        return "verde" if fase == "carrera" else "gris"

    def _bitacora(self):
        filas = [{"ts": i["ts"], "tipo": f"intervención ({i['subtipo']})", "origen": "web",
                  "texto": i.get("cmd", "")} for i in self.intervenciones]
        for ev in self.eventos:
            if ev.get("tipo") == "reintento":
                filas.append({"ts": ev.get("ts"), "tipo": "reintento", "origen": "auto",
                              "texto": f"acople E{ev.get('estacion')}"})
            elif ev.get("tipo") == "pit_ok":
                filas.append({"ts": ev.get("ts"), "tipo": "pit", "origen": "auto", "texto": f"E{ev.get('estacion')} ok"})
        for v in self.vueltas:
            filas.append({"ts": v.get("t_fin"), "tipo": "vuelta", "origen": "auto", "texto": f"vuelta {v.get('numero')}"})
        return sorted((f for f in filas if f["ts"] is not None), key=lambda f: f["ts"], reverse=True)[:40]

    def tablero(self, ahora: float) -> dict:
        c = self.carrera or {}
        carrito = self.resumen if self.piloto_vivo(ahora) else None
        en_tanda = self.equipo in c.get("equipos", [])
        autorizado = contrato.autorizado(self.turno)
        lat = sorted(self.latencias)
        return {
            "equipo": self.equipo, "ts": ahora, "modo": self.modo,
            "enlace": self.enlace_ok(ahora), "conectado": self.conectado,
            "tanda": c.get("tanda"), "fase": c.get("fase"), "en_tanda": en_tanda,
            "t_carrera": c.get("t_carrera"), "bandera": self.bandera,
            "bandera_tablero": self._bandera_tablero(carrito),
            "autorizado": autorizado,
            "puede_iniciar": bool(autorizado and en_tanda and c.get("fase") == "carrera"
                                  and carrito and carrito.get("estado") == "ESPERA"),
            "estaciones": {str(n): e for n, e in sorted(self.estaciones.items())},
            "estaciones_tablero": self._estaciones_tablero(carrito),
            "carrito": carrito,
            "solicitudes": self.solicitudes[-8:], "resultados": self.resultados[-8:],
            "vueltas": self.vueltas, "cronometro": self._vueltas_tablero(), "sectores": self._sectores(),
            "pits": self.pits[-16:],
            "intervenciones": self.intervenciones, "bitacora": self._bitacora(),
            "v_w": self.v_w, "bateria": self.bateria_v,
            "salud": {
                "odom_hz": self.hz("odom", ahora), "imu_hz": self.hz("imu", ahora),
                "tag_hz": self.hz("tag", ahora), "video_hz": self.hz("video", ahora),
                "latencia_ms": round(1000 * lat[len(lat) // 2]) if lat else None,
                "vision": self.vision, "vigilante": self.motivo_vigilante or "—",
                "vision_edad_s": (round(ahora - self.muestras["vision"][-1], 3)
                                  if self.muestras.get("vision") else None),
                "odom_edad_s": (round(ahora - self.muestras["odom"][-1], 3)
                                if self.muestras.get("odom") else None),
                "piloto": carrito is not None,
            },
            "mensajes": {"recibidos": self.recibidos, "invalidos": self.invalidos},
        }
