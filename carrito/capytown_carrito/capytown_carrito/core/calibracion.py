"""Estimador de calibración de distancia (cd) y giro (ca), sin rclpy.

escala real = medido / comandado
c <- c + alpha * (medida - c), con paso limitado para no oscilar.
Es el mismo modelo que la pestaña Simulador del reto.
"""
import math
from dataclasses import dataclass

from .geometria import wrap


@dataclass
class Calibrador:
    alpha: float = 0.35
    paso_max: float = 0.02         # cambio máximo por pit
    lim: tuple = (0.70, 1.30)      # 7 dic: el carrito real gira ~0,82 de lo comandado
    min_L: float = 0.30            # m: tramos más cortos no informan bien la escala
    min_phi: float = math.radians(20)
    cd: float = 1.0
    ca: float = 1.0

    def _filtrar(self, c, medida):
        paso = self.alpha * (medida - c)
        paso = max(-self.paso_max, min(self.paso_max, paso))
        return max(self.lim[0], min(self.lim[1], c + paso))

    def actualizar(self, pose_inicio, pose_medida, L_cmd: float, phi_cmd: float):
        """Compara lo comandado en el tramo con lo que midió el tag al llegar.

        pose_inicio: pose (medida) donde empezó el tramo.
        pose_medida: pose medida con el tag al terminar, en el mismo marco.
        Devuelve (cd, ca) actualizados.
        """
        d_med = math.hypot(pose_medida[0] - pose_inicio[0], pose_medida[1] - pose_inicio[1])
        a_med = wrap(pose_medida[2] - pose_inicio[2])
        if L_cmd >= self.min_L:
            self.cd = self._filtrar(self.cd, d_med / L_cmd)
        if abs(phi_cmd) >= self.min_phi:
            self.ca = self._filtrar(self.ca, a_med / phi_cmd)
        return self.cd, self.ca
