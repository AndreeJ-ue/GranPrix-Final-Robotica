"""Planificador de tramo y ejecutor en lazo abierto (sin rclpy).

Sección 3 del reto:
    giro      phi = atan2(dy, dx) - th
    distancia L   = hipot(dx, dy)
    ejecutor  gira phi / ca y avanza L / cd   (ca, cd = escala real estimada)
"""
import math
from dataclasses import dataclass

from .geometria import DOCKS, wrap


@dataclass
class Tramo:
    destino: int
    phi: float        # giro deseado, rad
    L: float          # avance deseado, m
    phi_cmd: float    # giro a comandar = phi / ca
    L_cmd: float      # avance a comandar = L / cd
    t_giro: float     # s
    t_avance: float   # s

    @property
    def t_previsto(self) -> float:
        return self.t_giro + self.t_avance


def planear(pose, destino: int, cd: float = 1.0, ca: float = 1.0,
            v: float = 0.10, w: float = 0.5, quedar_antes: float = 0.0) -> Tramo:
    """Tramo desde la pose creída hasta el dock `destino`, o hasta `quedar_antes` metros antes
    (el resto lo hace el acople guiado por el tag)."""
    tx, ty = DOCKS[destino]
    dx, dy = tx - pose[0], ty - pose[1]
    phi = wrap(math.atan2(dy, dx) - pose[2])
    L = max(0.0, math.hypot(dx, dy) - quedar_antes)
    phi_cmd, L_cmd = phi / ca, L / cd
    return Tramo(destino, phi, L, phi_cmd, L_cmd, abs(phi_cmd) / w, L_cmd / v)


def perfil(t: float, tramo: Tramo, v: float = 0.10, w: float = 0.5):
    """(v, w) a comandar en el instante t desde el inicio del tramo. (0, 0) al terminar.

    Giro en el sitio y luego recta, a velocidad constante. TODO fase 2: rampa de
    aceleración y corrección de rumbo con la IMU u odometría visual durante la recta.
    """
    if t < tramo.t_giro:
        return 0.0, math.copysign(w, tramo.phi_cmd)
    if t < tramo.t_previsto:
        return v, 0.0
    return 0.0, 0.0
