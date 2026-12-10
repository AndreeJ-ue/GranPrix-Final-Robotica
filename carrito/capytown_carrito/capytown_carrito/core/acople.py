"""Acople fino hacia la pose del dock (sin rclpy).

Entrada: pose del carrito en el marco del dock, rel = (dx, dy, dth); el dock está en
(0, 0, 0) mirando hacia +x (la dirección de llegada).

El carrito es diferencial (skid-steer) y no se mueve de lado. Un control polar solo, desde
tan cerca, no alcanza a corregir 4-5 cm laterales. Por eso la maniobra tiene dos fases:

  1. ATRAS: retrocede en línea recta hasta `retroceso` m detrás del dock, enderezando el rumbo.
  2. ADELANTE: control polar (rho, alpha, beta) hacia el dock:  v = k_rho·rho,
     w = k_alpha·alpha + k_beta·beta. Si se pasa del dock, vuelve a ATRAS.

Ganancias elegidas por barrido en un uniciclo a 30 Hz (ver test_core.py): los casos de
prueba entran en <= 3,3 s a 0,12 m/s. Hay que ajustarlas en el carrito real (fase 2).
El piloto debe llamar `reiniciar()` al empezar cada pit y alimentar `rel` a 30 Hz
integrando /odom entre lecturas del tag.
"""
import math
from dataclasses import dataclass

from .geometria import TOL_ANG, TOL_POS, wrap


@dataclass
class Acople:
    k_rho: float = 1.5
    k_alpha: float = 2.0
    k_beta: float = -2.0
    k_th_atras: float = 2.0      # endereza el rumbo al retroceder
    k_y_atras: float = 4.0       # y corrige un poco el lateral
    retroceso: float = 0.14      # m detrás del dock donde empieza la entrada (mínimo)
    pendiente: float = 2.5       # el retroceso crece con el error lateral: x <= -pendiente * |y|
    retroceso_max: float = 0.35  # para no perder el tag de vista
    v_max: float = 0.12
    w_max: float = 0.8
    pos_giro: float = 0.01       # m: más cerca que esto, solo se alinea el rumbo
    w_min_giro: float = 0.0      # rad/s mínimo al girar en el sitio (zona muerta del carrito real)
    k_giro: float = 2.0          # rad/s por rad al alinear el rumbo en el sitio
    tol_fin_pos: float = 0.01    # m: dónde se detiene la maniobra (ver terminado)
    tol_fin_ang: float = math.radians(2)
    # Alinear en el sitio a pulsos (7 dic): el carrito real tarda en responder (~0,3-0,5 s) y no gira
    # bajo ~0,2 rad/s. Girando continuo con el mínimo, se pasa de la banda y oscila. Con pulsos: gira
    # lo que falta a w_min_giro y se queda quieto `pausa_giro` s a que llegue la medición nueva.
    pausa_giro: float = 0.0      # s (0 = giro continuo, como antes)
    # Entrada "por línea" (10 dic). El control polar, cerca de la cruz y con 3-6 cm de error lateral,
    # pide girar hacia un lado a tope; el carrito real responde con ~0,4 s de retardo, se pasó 54° y
    # perdió el tag. Aquí el rumbo pedido queda acotado a `th_max` y baja con el error lateral, como
    # la retención de rumbo de la recta (que en el carrito real sí es estable: 0,4 cm en 2 m).
    linea: bool = False
    k_y: float = 4.0             # rad de rumbo por m de error lateral
    th_max: float = math.radians(14)
    k_th: float = 2.0            # rad/s por rad de error de rumbo
    w_linea: float = 0.30        # rad/s máximo en marcha
    v_min: float = 0.04
    tol_y: float = 0.02          # m de error lateral con el que se acepta llegar a la cruz
    ahora: float = 0.0           # lo fija el piloto antes de cada comando
    fase: str = ""
    _pulso_hasta: float = -1.0
    _quieto_hasta: float = -1.0
    _w_pulso: float = 0.0

    def reiniciar(self):
        self.fase = ""
        self._pulso_hasta = self._quieto_hasta = -1.0

    def comando(self, rel):
        """(v, w) para llevar el carrito desde `rel` al origen del dock."""
        x, y, th = rel
        if self.linea:
            return self._comando_linea(x, y, th)
        if math.hypot(x, y) <= self.pos_giro and self.fase != "ATRAS":
            # ya en posición: solo alinear el rumbo girando en el sitio (el control polar deja
            # a veces 3-4° de giro; visto en la carrera simulada, E2 quedó a 1,8 cm y 3,7°)
            self.fase = "GIRO"
            if abs(th) <= self.tol_fin_ang:
                return 0.0, 0.0
            w = max(-self.w_max, min(self.w_max, -self.k_giro * th))
            if w and abs(w) < self.w_min_giro:
                w = math.copysign(self.w_min_giro, w)
            if self.pausa_giro > 0.0:
                if self.ahora < self._pulso_hasta:
                    return 0.0, self._w_pulso
                if self.ahora < self._quieto_hasta:
                    return 0.0, 0.0
                dur = min(0.6, max(0.12, abs(th) / abs(w)))
                self._w_pulso, self._pulso_hasta = w, self.ahora + dur
                self._quieto_hasta = self._pulso_hasta + self.pausa_giro
            return 0.0, w
        if self.fase == "GIRO":
            self.fase = "ADELANTE"
        # Con mucho error lateral y poco espacio por delante, el control polar gira de más, se pasa
        # y oscila (en la simulación llegó a 60° y perdió el tag): primero hacer espacio.
        atras = min(self.retroceso_max, max(self.retroceso, self.pendiente * abs(y)))
        if not self.fase:
            self.fase = "ATRAS" if x > -atras else "ADELANTE"
        if self.fase == "ATRAS" and x <= -atras:
            self.fase = "ADELANTE"
        elif self.fase == "ADELANTE" and x > 0.01:
            self.fase = "ATRAS"

        if self.fase == "ATRAS":
            v, w = -self.v_max, -self.k_th_atras * th + self.k_y_atras * y
        else:
            rho = math.hypot(x, y)
            alpha = wrap(math.atan2(-y, -x) - th)
            beta = wrap(-th - alpha)
            v, w = self.k_rho * rho, self.k_alpha * alpha + self.k_beta * beta
        return (max(-self.v_max, min(self.v_max, v)),
                max(-self.w_max, min(self.w_max, w)))

    def _pulso(self, th):
        """w para alinear el rumbo en el sitio, a pulsos (ver pausa_giro)."""
        if abs(th) <= self.tol_fin_ang:
            return 0.0
        w = math.copysign(max(self.w_min_giro, min(self.w_max, self.k_giro * abs(th))), -th)
        if self.pausa_giro <= 0.0:
            return w
        if self.ahora < self._pulso_hasta:
            return self._w_pulso
        if self.ahora < self._quieto_hasta:
            return 0.0
        self._w_pulso, self._pulso_hasta = w, self.ahora + min(0.6, max(0.12, abs(th) / abs(w)))
        self._quieto_hasta = self._pulso_hasta + self.pausa_giro
        return w

    def _comando_linea(self, x, y, th):
        atras = min(self.retroceso_max, max(self.retroceso, self.pendiente * abs(y)))
        if not self.fase:
            en_cruz = abs(x) <= 0.015 and abs(y) <= self.tol_y
            self.fase = "GIRO" if en_cruz else ("ATRAS" if x > -atras else "ADELANTE")
        if self.fase == "ADELANTE" and x >= -0.008:
            self.fase = "GIRO" if abs(y) <= self.tol_y and x <= 0.02 else "ATRAS"
        elif self.fase == "ATRAS" and x <= -atras:
            self.fase = "ADELANTE"
        elif self.fase == "GIRO" and (abs(y) > 1.5 * self.tol_y or abs(x) > 0.03):
            self.fase = "ATRAS"
        if self.fase == "GIRO":
            return 0.0, self._pulso(th)
        if self.fase == "ATRAS":
            v, th_des = -self.v_max, 0.0
        else:
            v = max(self.v_min, min(self.v_max, -self.k_rho * x))
            th_des = max(-self.th_max, min(self.th_max, -self.k_y * y))
        w = max(-self.w_linea, min(self.w_linea, self.k_th * wrap(th_des - th)))
        return v, w

    @staticmethod
    def listo(rel, tol_pos=TOL_POS * 0.6, tol_ang=TOL_ANG * 0.6) -> bool:
        """Aceptable para pedir el pit: más estricto que la regla (4 cm, 6°) para no quedar al borde."""
        return math.hypot(rel[0], rel[1]) <= tol_pos and abs(rel[2]) <= tol_ang

    def terminado(self, rel, tol_pos=None, tol_ang=None) -> bool:
        """Dónde se detiene la maniobra: bastante más adentro que `listo`. Con un solo umbral el
        carrito frenaba justo en el borde y el ruido de la medición lo sacaba (FALLA en 2 de 5
        carreras simuladas)."""
        if self.linea and tol_pos is None and tol_ang is None:
            return self.fase == "GIRO" and abs(rel[2]) <= self.tol_fin_ang and abs(rel[1]) <= 1.5 * self.tol_y
        tol_pos = self.tol_fin_pos if tol_pos is None else tol_pos
        tol_ang = self.tol_fin_ang if tol_ang is None else tol_ang
        return math.hypot(rel[0], rel[1]) <= tol_pos and abs(rel[2]) <= tol_ang
