"""Mundo simulado para probar el piloto sin carrito: física, odometría, tag, estaciones y Race Control.

- Carrito: uniciclo. Lo que hace de verdad es lo comandado por las escalas reales (sd, sa) más ruido
  por paso. Es lo que el piloto no sabe y la recalibración tiene que descubrir.
- Odometría: integra el movimiento real con su propio error (los encoders no ven el patinaje).
- Tag: se ve solo cerca del dock y casi de frente, con ruido, a `hz_tag`.
- Estación: como el supervisor del curso. Rechaza la solicitud si la pose informada sale de
  4 cm o 6°; si no, pasa a CAMBIANDO y responde ok tras `t_cambio`.
- Race Control: valida cada vuelta como `pc_race/dominio/vuelta.py` (pits ok en E1..E4 en orden
  dentro de [t_inicio - 1 s, t_fin + 1 s], cada pit sirve a una sola vuelta).
"""
import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .geometria import TOL_ANG, TOL_POS, componer, pose_dock, relativa, wrap

Pose = Tuple[float, float, float]


@dataclass
class Mundo:
    sd: float = 1.01                 # escala real de distancia (el reto usa +1 % por defecto)
    sa: float = 0.988                # escala real de giro (-1,2 %)
    ruido_v: float = 0.005           # fracción por paso
    ruido_w: float = 0.004           # rad/s por paso
    deriva_odom: Tuple[float, float] = (0.004, 0.01)    # error de escala de la odometría (dist, giro)
    ruido_tag: Tuple[float, float] = (0.002, math.radians(0.3))
    hz_tag: float = 15.0
    latencia_tag: float = 0.0        # s desde la foto hasta que la lectura llega al piloto
    t_cambio: float = 5.0
    semilla: int = 1
    deriva_recta: float = 0.0        # rad/s de giro espurio al avanzar (un lado empuja más que el otro)
    sesgo_gyro: float = 0.004        # rad/s, sesgo del giróscopo (el piloto lo estima quieto)
    ruido_gyro: float = 0.002        # rad/s por lectura
    escala_gyro: float = 0.0         # error de escala del giróscopo
    pose: Pose = field(default_factory=lambda: pose_dock(1))
    odom: Pose = (0.0, 0.0, 0.0)
    t: float = 0.0
    _t_tag: float = 0.0
    estado_est: Dict[int, str] = field(default_factory=lambda: {n: "ESPERANDO" for n in (1, 2, 3, 4)})
    _pendientes: List[tuple] = field(default_factory=list)      # (t_listo, n, resultado)
    pits: List[dict] = field(default_factory=list)              # resultados ok (para Race Control)
    rechazos: int = 0
    wz: float = 0.0                  # velocidad angular real del último paso

    def __post_init__(self):
        self.rng = random.Random(self.semilla)

    # ------------------------------------------------------------ física
    def mover(self, v, w, dt):
        g = self.rng.gauss
        vr = v * self.sd * (1 + g(0, self.ruido_v))
        wr = w * self.sa + (g(0, self.ruido_w) if (v or w) else 0.0) + (self.deriva_recta if v > 0 else 0.0)
        self.wz = wr
        x, y, th = self.pose
        self.pose = (x + vr * math.cos(th) * dt, y + vr * math.sin(th) * dt, wrap(th + wr * dt))
        vo, wo = vr * (1 + self.deriva_odom[0]), wr * (1 + self.deriva_odom[1])
        xo, yo, tho = self.odom
        self.odom = (xo + vo * math.cos(tho) * dt, yo + vo * math.sin(tho) * dt, wrap(tho + wo * dt))
        self.t += dt

    # ------------------------------------------------------------ sensores
    def leer_tag(self) -> Optional[Tuple[int, Pose]]:
        if self.t - self._t_tag < 1.0 / self.hz_tag:
            return None
        self._t_tag = self.t
        for n in (1, 2, 3, 4):
            rel = relativa(pose_dock(n), self.pose)
            # visible hasta ~45 cm antes de la cruz (~75 cm de la cámara: un tag de 6 cm aún ocupa
            # ~70 px a 1280x720) y con el carrito girado menos de 35°
            if -0.45 < rel[0] < 0.25 and abs(rel[1]) < 0.20 and abs(rel[2]) < math.radians(35):
                g = self.rng.gauss
                return n, (rel[0] + g(0, self.ruido_tag[0]), rel[1] + g(0, self.ruido_tag[0]), rel[2] + g(0, self.ruido_tag[1]))
        return None

    def leer_imu(self) -> float:
        return self.wz * (1 + self.escala_gyro) + self.sesgo_gyro + self.rng.gauss(0, self.ruido_gyro)

    def error_real(self, n) -> Tuple[float, float]:
        rel = relativa(pose_dock(n), self.pose)
        return math.hypot(rel[0], rel[1]), rel[2]

    # ------------------------------------------------------------ estación
    def solicitud(self, msg: dict):
        n = msg["dock"]
        p = msg["pose"]
        if math.hypot(p["dx"], p["dy"]) > TOL_POS or abs(math.radians(p["dth"])) > TOL_ANG or self.estado_est[n] == "CAMBIANDO":
            self.rechazos += 1
            self._pendientes.append((self.t + 0.2, n, {"v": 1, "ts": self.t + 0.2, "equipo": msg["equipo"], "ok": False}))
            return
        self.estado_est[n] = "CAMBIANDO"
        deja = {None: "A", "A": "B", "B": "C", "C": None}[msg.get("pieza_trae")]
        e_pos, e_ang = self.error_real(n)
        ok = e_pos <= TOL_POS + 0.01 and abs(e_ang) <= TOL_ANG + math.radians(2)     # el brazo alcanza la cuna
        t_listo = self.t + self.t_cambio
        self._pendientes.append((t_listo, n, {"v": 1, "ts": t_listo, "equipo": msg["equipo"], "ok": ok,
                                               "pieza_dejo": deja if ok else None, "t_cambio": self.t_cambio}))

    def eventos_estacion(self):
        """Resultados que vencieron en este instante: [(n, msg)]."""
        listos = [x for x in self._pendientes if x[0] <= self.t]
        self._pendientes = [x for x in self._pendientes if x[0] > self.t]
        for _, n, msg in listos:
            if msg["ok"]:
                self.pits.append({"estacion": n, "ts": msg["ts"]})
            self.estado_est[n] = "LISTA" if msg["ok"] else self.estado_est[n]
        return [(n, msg) for _, n, msg in listos]

    # ------------------------------------------------------------ Race Control
    def validar_vueltas(self, vueltas: List[dict], tol=1.0) -> List[bool]:
        usados, validas = set(), []
        for v in sorted(vueltas, key=lambda m: m["numero"]):
            en_ventana = [(i, p) for i, p in enumerate(self.pits)
                          if i not in usados and v["t_inicio"] - tol <= p["ts"] <= v["t_fin"] + tol]
            recorrido = []
            for _, p in sorted(en_ventana, key=lambda x: x[1]["ts"]):
                if not recorrido or recorrido[-1] != p["estacion"]:
                    recorrido.append(p["estacion"])
            usados.update(i for i, _ in en_ventana)
            validas.append(recorrido == [1, 2, 3, 4])
        return validas


def simular(logica, mundo: Mundo, t_max=12 * 60.0, dt=1 / 30.0, tras_iniciar=None):
    """Corre la lógica del piloto contra el mundo. Devuelve dict con vueltas, eventos y llegadas."""
    logica.carrera({"tanda": "SIM", "fase": "carrera", "equipos": [logica.p.equipo]})
    logica.turno({"autorizado": True, "tanda": "SIM"})
    logica.orden("iniciar", 0.0)
    vueltas, eventos, llegadas, en_camino = [], [], [], []
    while mundo.t < t_max:
        logica.odom(mundo.odom, mundo.t)
        logica.imu(mundo.t, mundo.leer_imu())
        lect = mundo.leer_tag()
        if lect:
            en_camino.append((mundo.t, *lect))                 # foto tomada ahora, llega con latencia
        while en_camino and en_camino[0][0] + mundo.latencia_tag <= mundo.t + 1e-9:
            t_foto, n, rel = en_camino.pop(0)
            logica.tag(t_foto, n, rel, ahora=mundo.t)
        for n, msg in mundo.eventos_estacion():
            logica.resultado_estacion(n, msg)
        for n, est in mundo.estado_est.items():
            logica.estacion_estado(n, {"estado": est})
        antes = logica.estado.value
        v, w, msgs = logica.paso(mundo.t)
        if antes == "NAVEGANDO" and logica.estado.value == "ACOPLANDO":
            llegadas.append((logica.dock, *mundo.error_real(logica.dock)))
        for canal, m in msgs:
            if canal == "solicitud":
                mundo.solicitud(m)
            elif canal == "vuelta":
                vueltas.append(m)
            elif canal == "evento":
                eventos.append(m)
        if tras_iniciar:
            tras_iniciar(mundo, logica)
        if logica.estado.value in ("FIN", "FALLA"):
            break
        mundo.mover(v, w, dt)
    return {"vueltas": vueltas, "eventos": eventos, "llegadas": llegadas, "t": mundo.t,
            "validas": mundo.validar_vueltas(vueltas), "estado": logica.estado.value}
