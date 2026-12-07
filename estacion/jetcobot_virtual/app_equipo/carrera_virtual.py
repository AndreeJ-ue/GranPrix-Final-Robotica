"""Evaluador secuencial de datos offline.
No controla robots ni sustituye al supervisor oficial.
"""
from .sesion_offline import SesionOffline


class CarreraVirtual:
    def __init__(self):
        self.sesion = SesionOffline()
        self.pieza = None
        self.intercambios = 0
        self.vueltas = 0
        self.estado = "EN_CURSO"

    def evaluar(self, solicitud, resultado_simulado):
        if self.estado != "EN_CURSO":
            return {
                "ok": False,
                "error": "SESION_CERRADA"
            }

        estacion_esperada = f"E{self.intercambios % 4 + 1}"

        if (
            not isinstance(solicitud, dict)
            or "pieza" not in solicitud
            or solicitud.get("estacion") != estacion_esperada
            or solicitud.get("pieza") != self.pieza
        ):
            self.estado = "INTERRUMPIDA"
            return {
                "ok": False,
                "error": "SECUENCIA_INVALIDA"
            }

        respuesta = self.sesion.evaluar(
            solicitud, resultado_simulado
        )

        if not respuesta["ok"]:
            self.estado = "INTERRUMPIDA"
            return respuesta

        self.pieza = respuesta["pieza_dejo"]
        self.intercambios += 1
        self.vueltas = self.intercambios // 4

        if self.intercambios == 16:
            self.estado = "FINALIZADA"

        return respuesta

    def resumen(self):
        return {
            "estado": self.estado,
            "vueltas": self.vueltas,
            "intercambios": self.intercambios,
            "pieza": self.pieza,
            "modo": "SIMULACION_OFFLINE"
        }
