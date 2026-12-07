"""Evaluacion de intercambios ficticios.
Sin ROS, MQTT, hardware ni actuadores.
"""
import math
from .adaptador_offline import AdaptadorOffline

class SesionOffline:
    def __init__(self):
        self.adaptador = AdaptadorOffline()
        self.historial = {}

    def evaluar(self, solicitud, resultado_simulado):
        if not isinstance(solicitud, dict):
            return {"ok": False, "error": "SOLICITUD_INVALIDA"}

        ident = solicitud.get("id")
        if not isinstance(ident, str) or not ident:
            return {"ok": False, "error": "ID_INVALIDO"}

        if solicitud.get("modo") != "SIMULACION_OFFLINE":
            return {"ok": False, "error": "MODO_INVALIDO"}

        if ident in self.historial:
            return {"ok": False, "error": "DUPLICADO"}

        if not isinstance(resultado_simulado, dict):
            return {"ok": False, "error": "RESULTADO_INVALIDO"}

        if resultado_simulado.get("ok") is not True:
            return {"ok": False, "error": "FALLO_SIMULADO"}

        tiempo = resultado_simulado.get("tiempo_s")

        if type(tiempo) not in (int, float):
            return {"ok": False, "error": "TIEMPO_INVALIDO"}

        if not math.isfinite(tiempo) or tiempo < 0:
            return {"ok": False, "error": "TIEMPO_INVALIDO"}

        if tiempo > 10:
            return {"ok": False, "error": "LIMITE_EXCEDIDO"}

        respuesta = self.adaptador.procesar(solicitud)

        if respuesta["ok"]:
            self.historial[ident] = dict(respuesta)

        return respuesta
