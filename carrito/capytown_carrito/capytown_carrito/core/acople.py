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
    fase: str = ""

    def reiniciar(self):
        self.fase = ""

    def comando(self, rel):
        """(v, w) para llevar el carrito desde `rel` al origen del dock."""
        x, y, th = rel
        if math.hypot(x, y) <= self.pos_giro and self.fase != "ATRAS":
            # ya en posición: solo alinear el rumbo girando en el sitio (el control polar deja
            # a veces 3-4° de giro; visto en la carrera simulada, E2 quedó a 1,8 cm y 3,7°)
            self.fase = "GIRO"
            w = max(-self.w_max, min(self.w_max, -2.0 * th))
            if w and abs(w) < self.w_min_giro:
                w = math.copysign(self.w_min_giro, w)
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

    @staticmethod
    def listo(rel, tol_pos=TOL_POS * 0.6, tol_ang=TOL_ANG * 0.6) -> bool:
        """Aceptable para pedir el pit: más estricto que la regla (4 cm, 6°) para no quedar al borde."""
        return math.hypot(rel[0], rel[1]) <= tol_pos and abs(rel[2]) <= tol_ang

    @staticmethod
    def terminado(rel, tol_pos=0.01, tol_ang=math.radians(2)) -> bool:
        """Dónde se detiene la maniobra: bastante más adentro que `listo`. Con un solo umbral el
        carrito frenaba justo en el borde y el ruido de la medición lo sacaba (FALLA en 2 de 5
        carreras simuladas)."""
        return math.hypot(rel[0], rel[1]) <= tol_pos and abs(rel[2]) <= tol_ang
