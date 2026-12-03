"""Estaciones logicas de simulacion.
Sin ROS, actuadores ni conexiones a hardware.
"""

from carrito.comunicacion_mqtt import (
    SupervisorSimulado,
    ROLES
)

class EstacionVirtual:

    def __init__(self, numero):
        if type(numero) is not int or numero not in ROLES:
            raise ValueError("Estacion invalida")

        self.numero = numero
        self.supervisor = SupervisorSimulado(numero)
        self.solicitudes = 0
        self.exitos = 0
        self.rechazos = 0

    def recibir_control(self, topico, mensaje):
        return self.supervisor.control(topico, mensaje)

    def procesar(self, mensaje):
        self.solicitudes += 1
        resultado = self.supervisor.atender(mensaje)

        if resultado.get("ok") is True:
            self.exitos += 1
        else:
            self.rechazos += 1

        return resultado

    def resumen(self):
        return {
            "estacion": self.numero,
            "solicitudes": self.solicitudes,
            "exitos": self.exitos,
            "rechazos": self.rechazos,
            "modo": "simulacion"
        }


if __name__ == "__main__":
    estaciones = {
        n: EstacionVirtual(n) for n in ROLES
    }

    for estacion in estaciones.values():
        print(estacion.resumen())

    print("ESTACIONES VIRTUALES: 4/4 CREADAS")
