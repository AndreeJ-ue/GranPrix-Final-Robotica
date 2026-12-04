"""Tipos de la estrategia de cambio, tal como los describe el curso
(GranPrix/docs/arquitectura/02-jetcobot-estacion.md, "Lo que programa el equipo").

La plantilla oficial (`plantilla_equipo/`) todavía no existe en el repo del curso. Cuando llegue,
estos tipos se reemplazan por los suyos y solo cambia el import.
"""
from dataclasses import dataclass
from typing import Optional

PIEZAS = ("A", "B", "C")


@dataclass(frozen=True)
class PoseDock:
    """Pose del carrito en el dock, medida por el carrito. dx, dy en metros; dth en GRADOS."""
    dx: float
    dy: float
    dth: float


@dataclass(frozen=True)
class ResultadoCambio:
    ok: bool
    pieza_dejo: Optional[str]
    t_cambio: float
    error: Optional[str] = None
