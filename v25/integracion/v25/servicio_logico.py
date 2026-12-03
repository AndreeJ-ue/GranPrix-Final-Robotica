"""Servicio de simulacion aislada por procesos.
Sin ROS, motores ni hardware.
"""

from multiprocessing import Process, Pipe
from estacion.estacion_virtual import EstacionVirtual

def servicio(numero, canal):
    estacion = EstacionVirtual(numero)

    try:
        while True:
            operacion, datos = canal.recv()

            if operacion == "cerrar":
                break

            try:
                if operacion == "control":
                    topico, mensaje = datos
                    estacion.recibir_control(topico, mensaje)
                    respuesta = {"ok": True}

                elif operacion == "solicitud":
                    respuesta = estacion.procesar(datos)

                elif operacion == "resumen":
                    respuesta = estacion.resumen()

                else:
                    raise ValueError("Operacion desconocida")

                canal.send(respuesta)

            except Exception as error:
                canal.send({
                    "ok": False,
                    "error": str(error)
                })
    except EOFError:
        pass
    finally:
        canal.close()


class ServicioLogico:

    def __init__(self, numero):
        self.canal, hijo = Pipe()

        self.proceso = Process(
            target=servicio,
            args=(numero, hijo),
            daemon=True
        )

        self.proceso.start()
        hijo.close()

    def consultar(self, operacion, datos=None):
        self.canal.send((operacion, datos))

        if not self.canal.poll(2):
            raise TimeoutError("Servicio virtual sin respuesta")

        return self.canal.recv()

    def cerrar(self):
        try:
            if self.proceso.is_alive():
                self.canal.send(("cerrar", None))
                self.proceso.join(timeout=2)

            if self.proceso.is_alive():
                self.proceso.terminate()
                self.proceso.join()
        finally:
            self.canal.close()
