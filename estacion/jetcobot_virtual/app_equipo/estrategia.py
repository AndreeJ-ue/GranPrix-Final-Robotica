"""Estrategia de cambio de pieza del equipo 05: lo único que el curso nos deja programar en la estación.

El `supervisor_estacion` del curso ya hace: MQTT, turno, validar la pose (<= 4 cm y <= 6°), bandera
roja, tiempo máximo y congelar el brazo. Nosotros recibimos la pose medida por el carrito y lo que
trae, y movemos el brazo.

Rol de la estación, deducido de lo que trae el carrito:
    nada -> E1: carga A        A -> E2: recibe A, deja B
    B    -> E3: recibe B, deja C        C -> E4: recibe C, no deja nada
"""
import math
import time
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

from .brazo import Brazo
from .modelos import PoseDock, ResultadoCambio

ENTREGA = {None: "A", "A": "B", "B": "C", "C": None}

Punto = Tuple[float, float, float]     # x, y, z en el marco del brazo (m)


def _componer(base, rel):
    bx, by, bt = base
    rx, ry, rt = rel
    c, s = math.cos(bt), math.sin(bt)
    return (bx + c * rx - s * ry, by + s * rx + c * ry, bt + rt)


@dataclass
class Geometria:
    """Todo lo que hay que MEDIR en la mesa real. Los valores son los nominales del reto."""
    # Pose del dock en el marco del brazo (x, y, yaw). El eje del brazo está 29 cm a la derecha
    # del dock; con el marco del brazo alineado al del dock, el dock queda en (0, +0,29).
    T_brazo_dock: Tuple[float, float, float] = (0.0, 0.29, 0.0)
    cuna_lateral: float = 0.11       # m a la derecha del centro del carrito (o 0,09)
    z_cuna: float = -0.05            # m respecto al plano de la base del brazo
    z_seguro: float = 0.08           # altura de paso
    almacen: Dict[str, Punto] = field(default_factory=lambda: {
        "A": (0.16, -0.10, 0.0), "B": (0.16, -0.10, 0.0), "C": (0.16, -0.10, 0.0)})   # MEDIR
    recepcion: Punto = (0.16, 0.10, 0.0)                                                # MEDIR


def cuna_en_brazo(pose: PoseDock, g: Geometria) -> Tuple[float, float, float]:
    """(x, y, yaw) de la cuna en el marco del brazo, compensando la pose que midió el carrito."""
    carrito = (pose.dx, pose.dy, math.radians(pose.dth))
    cuna_dock = _componer(carrito, (0.0, -g.cuna_lateral, 0.0))
    return _componer(g.T_brazo_dock, cuna_dock)


class EstrategiaCambio:
    def __init__(self, brazo: Brazo, geometria: Optional[Geometria] = None, reloj=time.monotonic):
        self.brazo = brazo
        self.g = geometria or Geometria()
        self.reloj = reloj

    def _tomar(self, x, y, z, yaw):
        b, zs = self.brazo, self.g.z_seguro
        b.mover(x, y, zs, yaw)
        b.abrir_gripper()
        b.mover(x, y, z, yaw)
        b.cerrar_gripper()
        b.mover(x, y, zs, yaw)

    def _dejar(self, x, y, z, yaw):
        b, zs = self.brazo, self.g.z_seguro
        b.mover(x, y, zs, yaw)
        b.mover(x, y, z, yaw)
        b.abrir_gripper()
        b.mover(x, y, zs, yaw)

    def cambiar(self, pose: PoseDock, pieza_trae: Optional[str]) -> ResultadoCambio:
        t0 = self.reloj()
        if pieza_trae not in ENTREGA:
            return ResultadoCambio(False, None, 0.0, f"pieza desconocida: {pieza_trae!r}")
        entrega = ENTREGA[pieza_trae]
        cx, cy, cyaw = cuna_en_brazo(pose, self.g)
        zc = self.g.z_cuna
        try:
            if pieza_trae is not None:                 # E2, E3, E4: retirar lo que trae
                self._tomar(cx, cy, zc, cyaw)
                rx, ry, rz = self.g.recepcion
                self._dejar(rx, ry, rz, 0.0)
            if entrega is not None:                    # E1, E2, E3: entregar la siguiente
                ax, ay, az = self.g.almacen[entrega]
                self._tomar(ax, ay, az, 0.0)
                self._dejar(cx, cy, zc, cyaw)
        except Exception as error:                     # el supervisor congela el brazo
            return ResultadoCambio(False, None, self.reloj() - t0, str(error))
        return ResultadoCambio(True, entrega, self.reloj() - t0)
