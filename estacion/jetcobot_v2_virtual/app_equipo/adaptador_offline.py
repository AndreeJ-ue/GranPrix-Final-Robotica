"""Adaptador de datos para pruebas offline.
No utiliza MQTT, ROS, conexiones seriales ni actuadores.
"""
import math
from .inventario_virtual import InventarioVirtual

class AdaptadorOffline:
    def __init__(self):
        self.estaciones = {
            "E1": InventarioVirtual("E1", {"A": 4}),
            "E2": InventarioVirtual("E2", {"B": 4}),
            "E3": InventarioVirtual("E3", {"C": 4}),
            "E4": InventarioVirtual("E4", {})
        }

    def procesar(self, datos):
        if not isinstance(datos, dict):
            return {"ok": False, "error": "FORMATO_INVALIDO"}

        if datos.get("modo") != "SIMULACION_OFFLINE":
            return {"ok": False, "error": "MODO_NO_PERMITIDO"}

        estacion = datos.get("estacion")
        identificador = datos.get("id")
        pose = datos.get("pose")

        if estacion not in self.estaciones:
            return {"ok": False, "error": "ESTACION_INVALIDA"}

        if not isinstance(identificador, str) or not identificador:
            return {"ok": False, "error": "ID_INVALIDO"}

        if not isinstance(pose, dict):
            return {"ok": False, "error": "POSE_INVALIDA"}

        valores = [pose.get(k) for k in ("dx", "dy", "dth")]

        if not all(
            type(v) in (int, float) and math.isfinite(v)
            for v in valores
        ):
            return {"ok": False, "error": "POSE_INVALIDA"}

        dx, dy, dth = valores

        if math.hypot(dx, dy) > 0.04 or abs(dth) > 6:
            return {"ok": False, "error": "POSE_FUERA_DE_TOLERANCIA"}

        return self.estaciones[estacion].intercambiar(
            identificador, datos.get("pieza")
        )
