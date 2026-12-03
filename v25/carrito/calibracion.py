"""Estimación de escalas real/comandado. Unidades: metros y radianes."""
from dataclasses import dataclass
from math import isfinite


@dataclass
class Calibrador:
    cd: float = 1.0
    ca: float = 1.0
    alpha: float = 0.35
    paso_max: float = 0.03

    def __post_init__(self):
        if not (0 < self.alpha <= 1 and 0 < self.paso_max <= 1):
            raise ValueError('alpha o paso_max inválido')
        if not all(0.5 <= c <= 1.5 for c in (self.cd, self.ca)):
            raise ValueError('Escala inicial fuera de rango')

    def _actualizar(self, escala, comandado, medido, minimo):
        if not all(isfinite(x) for x in (comandado, medido)):
            return escala, False
        if abs(comandado) < minimo:
            return escala, False
        muestra = medido / comandado
        if not 0.5 <= muestra <= 1.5:
            return escala, False
        delta = self.alpha * (muestra - escala)
        delta = max(-self.paso_max, min(self.paso_max, delta))
        return escala + delta, True

    def actualizar_distancia(self, comandada, medida):
        self.cd, aceptada = self._actualizar(self.cd, comandada, medida, 0.10)
        return aceptada

    def actualizar_giro(self, comandado, medido):
        self.ca, aceptada = self._actualizar(self.ca, comandado, medido, 0.10)
        return aceptada

    def distancia_comandada(self, objetivo):
        if not isfinite(objetivo):
            raise ValueError('Objetivo inválido')
        return objetivo / self.cd

    def giro_comandado(self, objetivo):
        if not isfinite(objetivo):
            raise ValueError('Objetivo inválido')
        return objetivo / self.ca
