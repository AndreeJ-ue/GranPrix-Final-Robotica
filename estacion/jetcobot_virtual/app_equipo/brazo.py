"""Puerto del brazo y un brazo simulado para probar sin hardware.

El curso define el puerto `BrazoJetCobot` ("mover, abrir y cerrar gripper, soltar torque"), pero
aún no publica su firma exacta ni cómo se controla el JetCobot (librería, puerto, latencia).
`Brazo` es nuestra suposición: cuando llegue la plantilla, se adapta aquí y en ningún otro lado.

Marco del brazo: origen en el eje de la base, z hacia arriba, metros; yaw en radianes.
"""
import math
from dataclasses import dataclass, field
from typing import List, Protocol, Tuple


class Brazo(Protocol):
    def mover(self, x: float, y: float, z: float, yaw: float) -> None: ...
    def abrir_gripper(self) -> None: ...
    def cerrar_gripper(self) -> None: ...


ALCANCE = (0.10, 0.28)        # m desde el eje; a confirmar con el JetCobot real


class FueraDeAlcance(Exception):
    pass


@dataclass
class BrazoSimulado:
    """Registra cada orden, simula el tiempo de cada movimiento y falla si sale del alcance."""
    v_lineal: float = 0.10     # m/s del efector, supuesto
    t_gripper: float = 0.4     # s
    pose: Tuple[float, float, float, float] = (0.15, 0.0, 0.10, 0.0)
    tiempo: float = 0.0
    sosteniendo: bool = False
    ordenes: List[tuple] = field(default_factory=list)

    def mover(self, x, y, z, yaw):
        r = math.hypot(x, y)
        if not ALCANCE[0] <= r <= ALCANCE[1]:
            raise FueraDeAlcance(f"r = {r:.3f} m fuera de {ALCANCE}")
        d = math.dist(self.pose[:3], (x, y, z))
        self.tiempo += d / self.v_lineal
        self.pose = (x, y, z, yaw)
        self.ordenes.append(("mover", round(x, 3), round(y, 3), round(z, 3)))

    def abrir_gripper(self):
        self.tiempo += self.t_gripper
        self.sosteniendo = False
        self.ordenes.append(("abrir",))

    def cerrar_gripper(self):
        self.tiempo += self.t_gripper
        self.sosteniendo = True
        self.ordenes.append(("cerrar",))
