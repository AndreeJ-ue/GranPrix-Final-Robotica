"""Carrera de prueba en la laptop, sin ROS: nuestro piloto y nuestro puente contra Race Control real.

Corre en tiempo real y en un solo proceso:
  - el carrito: LogicaPiloto contra el mundo simulado (core/mundo.py: física, odometría, tag), con
    LogicaPuente y paho-mqtt como en `puente_web`. Si el enlace se cae, frena como el vigilante;
  - las 4 estaciones: validan la pose informada como el supervisor del curso (<= 4 cm, <= 6°),
    pasan a CAMBIANDO y contestan ok tras `--t-cambio` segundos. El brazo no se simula.
Race Control y el broker van aparte. Con `--crear-tanda` la crea por su API, directo en carrera,
y al terminar muestra su ranking: ahí se ve si nos cuenta las vueltas.

    python herramientas/carrera_laptop.py --host localhost --api http://127.0.0.1:8080 --crear-tanda

Requiere paho-mqtt. La clave del broker, si hace falta, va en GRANPRIX_MQTT_CLAVE.
"""
import argparse
import json
import math
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path

import paho.mqtt.client as mqtt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "carrito" / "capytown_carrito"))
from capytown_carrito.core import contrato as c                          # noqa: E402
from capytown_carrito.core.logica_piloto import LogicaPiloto, Parametros  # noqa: E402
from capytown_carrito.core.mundo import Mundo                             # noqa: E402
from capytown_carrito.core.puente import LogicaPuente, SondaEnlace, t_conexion  # noqa: E402

DEJA = {None: "A", "A": "B", "B": "C", "C": None}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def cliente(identificador, usuario):
    try:
        cl = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=identificador)
    except AttributeError:
        cl = mqtt.Client(client_id=identificador)
    if usuario:
        cl.username_pw_set(usuario, os.environ.get("GRANPRIX_MQTT_CLAVE"))
    cl.reconnect_delay_set(0.5, 2.0)
    return cl


# ------------------------------------------------------------------ estaciones
class Estaciones:
    def __init__(self, args):
        self.t_cambio = args.t_cambio
        self.cl = cliente("sim-estaciones-eq05", args.usuario_estaciones)
        self.cl.on_connect = lambda c_, *_: c_.subscribe("granprix/estacion/+/solicitud", qos=1)
        self.cl.on_message = self.on_solicitud
        self.estado = {n: "LIBRE" for n in (1, 2, 3, 4)}
        self.cl.connect_async(args.host, args.port, keepalive=5)
        self.cl.loop_start()
        threading.Thread(target=self.latidos, daemon=True).start()

    def publicar_estado(self, n, estado):
        self.estado[n] = estado
        self.cl.publish(f"granprix/estacion/{n}/estado", c.a_json({"v": 1, "ts": time.time(), "estado": estado}),
                        qos=1, retain=True)

    def latidos(self):
        while True:
            for n, e in list(self.estado.items()):
                self.publicar_estado(n, e)
            time.sleep(1.0)

    def on_solicitud(self, _c, _u, m):
        n = int(m.topic.split("/")[2])
        s = json.loads(m.payload)
        p = s["pose"]
        e_cm, e_g = math.hypot(p["dx"], p["dy"]) * 100, abs(p["dth"])
        top = f"granprix/estacion/{n}/resultado"
        if e_cm > 4.0 or e_g > 6.0 or self.estado[n] == "CAMBIANDO":
            log(f"  E{n}: RECHAZO ({e_cm:.1f} cm, {e_g:.1f}°)")
            self.cl.publish(top, c.a_json({"v": 1, "ts": time.time(), "equipo": s["equipo"], "ok": False}), qos=1)
            return
        log(f"  E{n}: cambiando ({e_cm:.1f} cm, {e_g:.1f}°, trae {s.get('pieza_trae')})")
        self.publicar_estado(n, "CAMBIANDO")

        def listo():
            self.cl.publish(top, c.a_json({"v": 1, "ts": time.time(), "equipo": s["equipo"], "ok": True,
                                           "pieza_dejo": DEJA[s.get("pieza_trae")], "t_cambio": self.t_cambio}), qos=1)
            self.publicar_estado(n, "LIBRE")
        threading.Timer(self.t_cambio, listo).start()


# ------------------------------------------------------------------ carrito
class Carrito:
    def __init__(self, args):
        self.args = args
        self.lock = threading.Lock()
        self.P = LogicaPuente(args.equipo)
        self.L = LogicaPiloto(Parametros(equipo=args.equipo, vueltas=args.vueltas))
        self.M = Mundo(sd=1.01, sa=0.988, semilla=args.semilla)
        self.cl = cliente(f"carrito{args.equipo:02d}", args.usuario or f"carrito{args.equipo:02d}")
        self.cl.will_set(*self.P.will()[:2], qos=1, retain=True)
        self.cl.on_connect = self.on_connect
        self.cl.on_disconnect = lambda *_: self._con_lock(self.P.al_desconectar)
        self.sondas = SondaEnlace()            # igual que puente_web: solo cuenta el PUBACK de la sonda
        self.cl.on_message = self.on_message
        self.cl.connect_async(args.host, args.port, keepalive=5)
        self.cl.loop_start()
        self.enlace_prev = None
        self.cortes = []                       # (t, ok) cambios del enlace

    def _con_lock(self, f, *a):
        with self.lock:
            f(*a)

    def publicar(self, salidas):
        for t, p, q, r in salidas:
            info = self.cl.publish(t, p, qos=q, retain=r)
            if t == t_conexion(self.args.equipo) and q == 1 and not r:
                self.sondas.enviada(info)

    def on_connect(self, cl, _u, _f, rc, *_):
        with self.lock:
            salidas = self.P.al_conectar(time.time())
        cl.subscribe(self.P.suscripciones())
        self.publicar(salidas)
        log("carrito: conectado al broker")

    def on_message(self, _c, _u, m):
        with self.lock:
            for ros, data in self.P.entrante(m.topic, m.payload):
                if ros == "/granprix/estado":
                    self.L.carrera(json.loads(data))
                elif ros == "/granprix/turno":
                    self.L.turno(json.loads(data))
                elif ros == "/granprix/bandera":
                    self.L.bandera(data)
                elif ros == "/estacion/estado":
                    d = json.loads(data)
                    self.L.estacion_estado(d["n"], d["msg"])
                elif ros == "/estacion/resultado":
                    d = json.loads(data)
                    self.L.resultado_estacion(d["n"], d["msg"])

    def correr(self, t_max):
        dt_obj, t_prev = 1 / 30, time.time()
        t_sonda = t_tel = t_est = 0.0
        estado_prev = None
        while time.time() - self.t0 < t_max:
            t = time.time()
            dt, t_prev = min(t - t_prev, 0.1), t
            with self.lock:
                self.L.odom(self.M.odom)
                lect = self.M.leer_tag()              # a hz_tag según el reloj del mundo (avanza en mover)
                if lect:
                    self.L.tag(t, *lect)
                v, w, msgs = self.L.paso(t)
                if self.sondas.confirmada():
                    self.P.ack(t)
                enlace = self.P.enlace_ok(t)
                salidas = [s for canal, m in msgs if canal in ("solicitud", "evento", "vuelta")
                           for s in self.P.saliente(canal, json.dumps(m))]
                if t - t_est >= 0.5:
                    self.P.estado_piloto(json.dumps(self.L.resumen()), t)
                    t_est = t
                if self.P.conectado and t - t_sonda >= 0.2:
                    salidas.append(self.P.sonda(t))
                    t_sonda = t
                if self.P.conectado and t - t_tel >= 0.2:
                    salidas.append(self.P.telemetria(t, velocidad=round(v, 3)))
                    t_tel = t
                estado = self.L.estado.value
            self.publicar(salidas)
            for canal, m in msgs:
                if canal == "solicitud":
                    log(f"carrito: solicitud E{m['dock']} pose {m['pose']}")
                elif canal == "vuelta":
                    log(f"carrito: VUELTA {m['numero']} en {m['t_fin'] - m['t_inicio']:.1f} s")
            if enlace != self.enlace_prev:
                self.cortes.append((t, enlace))
                log(f"carrito: enlace {'OK' if enlace else 'PERDIDO -> frena'}")
                self.enlace_prev = enlace
            if estado != estado_prev:
                log(f"carrito: {estado}")
                estado_prev = estado
            if not enlace:
                v = w = 0.0                          # lo que haría el vigilante
            self.M.mover(v, w, dt)
            if estado in ("FIN", "FALLA"):
                return estado
            time.sleep(max(0.0, dt_obj - (time.time() - t)))
        return "TIEMPO"


def api(base, ruta, datos=None):
    req = urllib.request.Request(base + ruta, method="POST" if datos is not None else "GET",
                                 data=None if datos is None else json.dumps(datos).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read() or b"null")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--usuario", default="", help="vacío: carritoNN")
    ap.add_argument("--usuario-estaciones", default="")
    ap.add_argument("--equipo", type=int, default=5)
    ap.add_argument("--vueltas", type=int, default=1)
    ap.add_argument("--t-cambio", type=float, default=5.0)
    ap.add_argument("--semilla", type=int, default=1)
    ap.add_argument("--api", default="http://127.0.0.1:8080")
    ap.add_argument("--crear-tanda", action="store_true", help="crea la tanda por la API, directo en carrera")
    ap.add_argument("--esperar-corte", type=float, default=0.0,
                    help="al terminar, sigue conectado estos segundos para probar un corte del broker")
    ap.add_argument("--solo-corte", action="store_true", help="sin carrera: solo la prueba del corte")
    ap.add_argument("--sin-estaciones", action="store_true",
                    help="no simula las estaciones: las atienden estacion/brazo_mqtt (brazos o simuladas)")
    a = ap.parse_args()

    if not a.sin_estaciones:
        Estaciones(a)
    car = Carrito(a)
    time.sleep(1.5)
    if a.solo_corte:
        a.esperar_corte = a.esperar_corte or 30.0
    elif a.crear_tanda:
        log("Race Control: tanda", api(a.api, "/api/tanda", {"equipos": [a.equipo], "con_calentamiento": False}))
    if not a.solo_corte:
        correr_carrera(a, car)
    if a.esperar_corte:
        esperar_corte(a, car)


def correr_carrera(a, car):
    time.sleep(1.0)
    with car.lock:
        car.L.orden("iniciar", time.time())
    car.t0 = time.time()
    fin = car.correr(t_max=a.vueltas * 150 + 60)
    log(f"carrito terminó: {fin}")
    time.sleep(2.0)                                     # que Race Control procese la última vuelta
    try:
        e = api(a.api, "/api/estado")
        nuestro = [r for r in e["ranking"] if r["equipo"] == a.equipo]
        log("Race Control ranking:", json.dumps(nuestro))
        log("Race Control offline:", e["offline"], "métricas:", json.dumps(e["metricas"]))
        for av in e["avisos"][-6:]:
            log("  aviso:", av)
    except OSError as err:
        log("no pude leer la API de Race Control:", err)


def esperar_corte(a, car):
    log(f"esperando {a.esperar_corte:.0f} s: corta el broker para medir cuánto tarda en frenar")
    t_fin, t_sonda = time.time() + a.esperar_corte, 0.0
    while time.time() < t_fin:
        t = time.time()
        with car.lock:
            if car.sondas.confirmada():
                car.P.ack(t)
            ok = car.P.enlace_ok(t)
            # sonda y telemetría, como el carrito real: la telemetría (QoS 0) no debe tapar el corte
            sonda = [car.P.sonda(t), car.P.telemetria(t)] if car.P.conectado and t - t_sonda >= 0.2 else []
        if sonda:
            car.publicar(sonda)
            t_sonda = t
        if ok != car.enlace_prev:
            log(f"carrito: enlace {'OK' if ok else 'PERDIDO -> frena'} (t={t:.3f})")
            car.enlace_prev = ok
        time.sleep(0.02)


if __name__ == "__main__":
    main()
