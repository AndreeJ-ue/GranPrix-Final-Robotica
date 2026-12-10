"""Relevo de odometría para el simulador: /odom del simulador -> /odom_eq05, con fallas a pedido.

En el carrito real /odom_eq05 lo publica odom_corrector (desde /odom_raw del ESP32). En el simulador
lo publica relevo_odom, así el piloto lee el mismo tópico en los dos. Además permite reproducir las
fallas que vimos el 7 dic, para probar las protecciones del piloto:

  normal     pasa la pose tal cual
  congelar   repite la última pose (la odometría "no ve" el movimiento: 2,5 vueltas en el sitio)
  cortar     no publica nada (corte de micro-ROS)
  saltar     una vez: suma un salto grande (+1,5 m, +60°) y sigue normal desde ahí (ESP32 reconectado)
"""
import math

from .geometria import componer

MODOS = ("normal", "congelar", "cortar", "saltar")
SALTO = (1.5, -1.0, math.radians(60.0))


class Relevo:
    def __init__(self):
        self.ultima = None
        self.offset = (0.0, 0.0, 0.0)
        self.salto_hecho = False

    def pasar(self, pose, modo="normal"):
        """Pose del simulador -> pose a publicar, o None si no se publica."""
        if modo not in MODOS:
            modo = "normal"
        if modo == "cortar":
            return None
        if modo == "congelar" and self.ultima is not None:
            return self.ultima
        if modo == "saltar" and not self.salto_hecho:
            self.offset = componer(self.offset, SALTO)
            self.salto_hecho = True
        if modo != "saltar":
            self.salto_hecho = False
        salida = componer(self.offset, pose)
        self.ultima = salida
        return salida
