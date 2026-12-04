"""Reglas del vigilante, sin rclpy: decide si la orden del piloto pasa a las ruedas.

Pasa la orden solo si:
  - no hay E-STOP. El E-STOP queda ENCLAVADO: solo lo libera una orden "reanudar" explícita.
    Ni reconectar el broker ni volver a verde lo liberan;
  - la bandera no es roja. Al volver la verde sigue solo: es lo que espera el reto, y una orden
    humana contaría como intervención;
  - el broker confirmó la sonda hace menos de `latido_max` (1,5 s, regla del reto). Un enlace
    False frena al instante. El plazo cubre el caso en que el puente mismo se cae y deja de hablar.
    Si el enlace se PIERDE después de haberlo tenido, queda enclavado ("enlace_perdido") aunque
    el broker vuelva: hace falta "reanudar" (decisión del equipo, 4 dic, como el vigilante V2 de
    Simón). Al arrancar, antes del primer latido, no hay nada que enclavar;
  - la orden del piloto es reciente (`orden_max`). Si el piloto se cuelga, frena.
Además recorta a los máximos del reto: 0,20 m/s y 0,8 rad/s, y descarta NaN.

El motivo de parada se publica para que el piloto congele sus relojes. Si no, un tramo en lazo
abierto (por tiempo) creería haber avanzado mientras las ruedas estaban frenadas.
"""
import math
from typing import Optional, Tuple

V_MAX, W_MAX = 0.20, 0.8
# Motivos que el piloto debe tratar como pausa. "sin_orden" no está: lo causa el propio piloto.
PAUSA_PILOTO = ("estop", "bandera_roja", "sin_broker", "enlace_perdido")


def _recortar(x: float, lim: float) -> float:
    if x is None or not math.isfinite(x):
        return 0.0
    return max(-lim, min(lim, x))


class Vigilancia:
    def __init__(self, latido_max: float = 1.5, orden_max: float = 0.3):
        self.latido_max = latido_max
        self.orden_max = orden_max
        self.t_latido: Optional[float] = None
        self.t_orden: Optional[float] = None
        self.orden = (0.0, 0.0)
        self.roja = False
        self.estop = False
        self.enlace_visto = False           # hubo al menos un latido bueno
        self.enlace_perdido = False         # enclavado: solo lo libera "reanudar"

    def latido(self, t: float, ok: bool):
        if ok:
            self.t_latido, self.enlace_visto = t, True
        else:
            self.t_latido = None
            self.enlace_perdido = self.enlace_perdido or self.enlace_visto

    def orden_piloto(self, t: float, v: float, w: float):
        self.orden, self.t_orden = (v, w), t

    def bandera(self, color: str):
        self.roja = (color or "").strip().lower() == "roja"

    def comando(self, cmd: str):
        if cmd == "estop":
            self.estop = True
        elif cmd == "reanudar":
            # si el broker sigue caído, se vuelve a enclavar en cuanto venza el latido
            self.estop = self.enlace_perdido = False

    def motivo(self, t: float) -> Optional[str]:
        if self.estop:
            return "estop"
        if self.roja:
            return "bandera_roja"
        if self.t_latido is None or t - self.t_latido > self.latido_max:
            self.enlace_perdido = self.enlace_perdido or self.enlace_visto
            return "sin_broker"
        if self.enlace_perdido:
            return "enlace_perdido"
        if self.t_orden is None or t - self.t_orden > self.orden_max:
            return "sin_orden"
        return None

    def salida(self, t: float) -> Tuple[float, float, Optional[str]]:
        m = self.motivo(t)
        if m is not None:
            return 0.0, 0.0, m
        return _recortar(self.orden[0], V_MAX), _recortar(self.orden[1], W_MAX), None
