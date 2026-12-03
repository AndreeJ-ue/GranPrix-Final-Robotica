"""Planificador geométrico de GranPrix. Metros y radianes, marco map nominal.
No publica comandos ROS ni ejecuta movimientos. Las correcciones son de lazo abierto.
"""
from dataclasses import dataclass
from math import atan2, hypot, isfinite, pi, sin, cos
from types import MappingProxyType
from .calibracion import Calibrador


def normalizar_angulo(angulo):
    """Ángulo equivalente en [-pi, pi)."""
    if not isfinite(angulo):
        raise ValueError('Ángulo inválido')
    return (angulo + pi) % (2 * pi) - pi


@dataclass(frozen=True)
class Pose:
    x: float
    y: float
    theta: float

    def __post_init__(self):
        if not all(isfinite(v) for v in (self.x, self.y, self.theta)):
            raise ValueError('Pose inválida')


# Coordenadas nominales del enunciado, NO sustituyen dock_frames.yaml.
DOCKS = MappingProxyType({
    1: Pose(0.4, 0.4, -pi / 2),
    2: Pose(2.4, 0.4, 0.0),
    3: Pose(2.4, 2.4, pi / 2),
    4: Pose(0.4, 2.4, pi),
})


def siguiente_estacion(estacion):
    if type(estacion) is not int or estacion not in DOCKS:
        raise ValueError('Estación inválida: debe ser 1, 2, 3 o 4')
    return estacion % 4 + 1


@dataclass(frozen=True)
class PlanTramo:
    destino: int
    distancia: float
    giro: float
    distancia_comandada: float
    giro_comandado: float
    rumbo: float
    orientacion_dock: float


def planificar_tramo(pose, destino, calibrador):
    """Calcula giro inicial y avance; no realiza acople final."""
    if type(destino) is not int or destino not in DOCKS:
        raise ValueError('Destino inválido')
    if not isinstance(pose, Pose) or not isinstance(calibrador, Calibrador):
        raise TypeError('Se requieren Pose y Calibrador')
    dock = DOCKS[destino]
    dx, dy = dock.x - pose.x, dock.y - pose.y
    distancia = hypot(dx, dy)
    if distancia <= 1e-9:
        # Ya estamos en el destino: no inventar un rumbo de desplazamiento.
        distancia = 0.0
        rumbo = normalizar_angulo(pose.theta)
    else:
        rumbo = atan2(dy, dx)
    giro = normalizar_angulo(rumbo - pose.theta)
    return PlanTramo(destino, distancia, giro,
                     calibrador.distancia_comandada(distancia),
                     calibrador.giro_comandado(giro), rumbo, dock.theta)


def error_acople(pose, destino):
    """Error de pose respecto al dock, en sus ejes locales (m, m, rad)."""
    if type(destino) is not int or destino not in DOCKS:
        raise ValueError('Destino inválido')
    dock = DOCKS[destino]
    dx, dy = pose.x - dock.x, pose.y - dock.y
    c, s = cos(dock.theta), sin(dock.theta)
    return c * dx + s * dy, -s * dx + c * dy, normalizar_angulo(pose.theta - dock.theta)


def acople_valido(pose, destino):
    dx, dy, dtheta = error_acople(pose, destino)
    return hypot(dx, dy) <= 0.04 + 1e-12 and abs(dtheta) <= pi / 30 + 1e-12


def giro_alineacion(pose, destino, calibrador):
    """Giro restante desde una nueva pose medida, separado del tramo."""
    _, _, dtheta = error_acople(pose, destino)
    return calibrador.giro_comandado(normalizar_angulo(-dtheta))
