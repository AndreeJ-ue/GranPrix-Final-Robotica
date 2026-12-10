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

from .geometria import TOL_ANG, TOL_POS, componer, pose_dock, relativa, wrap  # noqa: F401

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
    zona_muerta_w: float = 0.0       # rad/s: bajo esto no gira en el sitio (real ~0,2, RC-1)
    saltos_odom: float = 0.0         # saltos de /odom por segundo (en el carrito: -15 m, +54°)
    corte_odom: Optional[Tuple[float, float]] = None   # (desde, hasta) s: /odom no llega
    odom_congelada: Optional[Tuple[float, float]] = None   # (desde, hasta) s: llega, pero no cambia
    retardo_cmd: float = 0.0         # s entre la orden y el movimiento (RC-1 midió ~0,47 s al arrancar)
    tag_de_frente: bool = False      # como la cámara real (7 dic): el giro leído es el de un tag que
                                     # mira a la cámara; la posición del tag sí es la real
    vista: float = 0.45              # m antes de la cruz desde donde se ve el tag
    fov: bool = False                # True: ve el tag como la cámara real, hasta `vista` + 0,3 m y ±30°
    giro_en_marcha: float = 1.0      # fracción real de lo que la odometría cree girar avanzando (10 dic: ~0,3)
    hz_odom: float = 0.0             # 0 = en cada paso; el carrito real ~11 Hz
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
    # otros equipos (5 por tanda, mismas cruces, turno por orden de llegada)
    otros: float = 0.0               # llegadas de otros carritos por estación y por minuto
    publicar_turno: bool = False     # True si el carrito pudiera leer granprix/estacion/<n>/turno
    fases_otro: Tuple[float, float, float] = (4.0, 6.0, 2.0)   # s acoplando (ESPERANDO), CAMBIANDO, LISTA
    otro: Dict[int, tuple] = field(default_factory=dict)        # n -> (fase, t_fin)
    turno_est: Dict[int, Optional[int]] = field(default_factory=lambda: {n: None for n in (1, 2, 3, 4)})
    choques: int = 0                 # pasos con nuestro carrito en una cruz ocupada por otro
    ocupaciones: int = 0

    def __post_init__(self):
        self.rng = random.Random(self.semilla)

    # ------------------------------------------------------------ física
    def mover(self, v, w, dt):
        g = self.rng.gauss
        vr = v * self.sd * (1 + g(0, self.ruido_v))
        wr = w * self.sa + (g(0, self.ruido_w) if (v or w) else 0.0) + (self.deriva_recta if v > 0 else 0.0)
        if v == 0.0 and abs(w) < self.zona_muerta_w:     # en el sitio, el carrito real no gira bajo ~0,2 rad/s
            wr = 0.0
        if v != 0.0:
            real, wr_odom = wr * self.giro_en_marcha, wr
        else:
            real = wr_odom = wr
        wr = real
        self.wz = wr
        x, y, th = self.pose
        self.pose = (x + vr * math.cos(th) * dt, y + vr * math.sin(th) * dt, wrap(th + wr * dt))
        vo, wo = vr * (1 + self.deriva_odom[0]), wr_odom * (1 + self.deriva_odom[1])
        xo, yo, tho = self.odom
        self.odom = (xo + vo * math.cos(tho) * dt, yo + vo * math.sin(tho) * dt, wrap(tho + wo * dt))
        if self.saltos_odom and self.rng.random() < self.saltos_odom * dt:
            u = self.rng.uniform
            self.odom = (self.odom[0] + u(-3, 3), self.odom[1] + u(-3, 3), wrap(self.odom[2] + u(-1.5, 1.5)))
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
            if self.fov:
                cam = componer(rel, (0.12, 0.0, 0.0))
                bx, by = 0.38 - cam[0], -cam[1]
                ve = (bx > 0.05 and math.hypot(bx, by) < self.vista + 0.3 and abs(math.atan2(by, bx)) < math.radians(60)
                      and abs(wrap(math.atan2(by, bx) - cam[2])) < math.radians(30))
            else:
                ve = None
            if ve if ve is not None else -self.vista < rel[0] < 0.25 and abs(rel[1]) < 0.20 and abs(rel[2]) < math.radians(35):
                g = self.rng.gauss
                rel = (rel[0] + g(0, self.ruido_tag[0]), rel[1] + g(0, self.ruido_tag[0]), rel[2] + g(0, self.ruido_tag[1]))
                if self.tag_de_frente:
                    T = (0.38, 0.0, math.pi)
                    tag = relativa(rel, T)                       # tag en el marco del carrito
                    psi = math.atan2(-tag[1], 0.12 - tag[0])     # su normal apunta a la cámara (12 cm)
                    rel = componer(T, relativa((tag[0], tag[1], psi), (0.0, 0.0, 0.0)))
                return n, rel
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
        if (math.hypot(p["dx"], p["dy"]) > TOL_POS or abs(math.radians(p["dth"])) > TOL_ANG
                or self.estado_est[n] != "ESPERANDO" or n in self.otro):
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

    def distancia_cruz(self, n) -> float:
        x, y, _ = self.pose
        dx, dy, _ = pose_dock(n)
        return math.hypot(x - dx, y - dy)

    def actualizar_estaciones(self, dt):
        """Cada paso: la estación vuelve a ESPERANDO cuando nuestro carrito se va, y otros equipos
        llegan a las cruces (solo si nuestro carrito no está cerca: por orden de llegada, si ya
        estamos ahí, el turno es nuestro)."""
        for n in (1, 2, 3, 4):
            if n in self.otro:
                fase, t_fin = self.otro[n]
                if self.distancia_cruz(n) < 0.25:
                    self.choques += 1
                if self.t >= t_fin:
                    sig = {"ESPERANDO": "CAMBIANDO", "CAMBIANDO": "LISTA", "LISTA": None}[fase]
                    if sig is None:
                        del self.otro[n]
                        self.estado_est[n], self.turno_est[n] = "ESPERANDO", None
                    else:
                        dur = self.fases_otro[("ESPERANDO", "CAMBIANDO", "LISTA").index(sig)]
                        self.otro[n] = (sig, self.t + dur)
                        self.estado_est[n] = sig
                continue
            if self.estado_est[n] == "LISTA" and self.distancia_cruz(n) > 0.35:
                self.estado_est[n] = "ESPERANDO"                 # nuestro carrito ya se fue
            libre = self.estado_est[n] == "ESPERANDO" and not any(x[1] == n for x in self._pendientes)
            if (self.otros > 0 and libre and self.distancia_cruz(n) > 0.8
                    and self.rng.random() < self.otros / 60.0 * dt):
                self.otro[n] = ("ESPERANDO", self.t + self.fases_otro[0])
                self.turno_est[n] = 9                            # otro equipo
                self.ocupaciones += 1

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
    t_od = -1.0
    while mundo.t < t_max:
        toca = mundo.hz_odom <= 0 or mundo.t - t_od >= 1.0 / mundo.hz_odom - 1e-9
        t_od = mundo.t if toca else t_od
        c, f = mundo.corte_odom, mundo.odom_congelada
        if f and f[0] <= mundo.t < f[1]:
            mundo._congelada = getattr(mundo, "_congelada", None) or mundo.odom
            logica.odom(mundo._congelada, mundo.t)
        elif toca and not (c and c[0] <= mundo.t < c[1]):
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
        mundo.actualizar_estaciones(dt)
        for n, est in mundo.estado_est.items():
            logica.estacion_estado(n, {"estado": est})
            if mundo.publicar_turno:
                cerca = mundo.distancia_cruz(n) < 0.3 and n not in mundo.otro
                logica.estacion_turno(n, {"equipo": mundo.turno_est[n] if n in mundo.otro else
                                          (logica.p.equipo if cerca else None)})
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
        if mundo.retardo_cmd > 0:
            cola = mundo.__dict__.setdefault("_cola_cmd", [])
            cola.append((mundo.t + mundo.retardo_cmd, v, w))
            while len(cola) > 1 and cola[1][0] <= mundo.t:
                cola.pop(0)
            v, w = (cola[0][1], cola[0][2]) if cola[0][0] <= mundo.t else (0.0, 0.0)
        mundo.mover(v, w, dt)
    return {"vueltas": vueltas, "eventos": eventos, "llegadas": llegadas, "t": mundo.t,
            "validas": mundo.validar_vueltas(vueltas), "estado": logica.estado.value}
