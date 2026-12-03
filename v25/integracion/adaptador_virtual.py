"""Adaptador asincrono de pruebas de laboratorio.
Sin ROS, actuadores ni hardware.
"""

from concurrent.futures import ThreadPoolExecutor
from integracion.contrato_virtual import convertir

class AdaptadorVirtual:

    def __init__(self):
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.futuro = None

    def solicitar(self, dock, obtener_respuesta):
        if self.futuro is not None:
            raise RuntimeError("Solicitud pendiente")

        def tarea():
            respuesta = obtener_respuesta()
            return convertir(dock, respuesta)

        self.futuro = self.executor.submit(tarea)

    def consultar(self):
        if self.futuro is None:
            return None

        if not self.futuro.done():
            return None

        futuro = self.futuro
        self.futuro = None
        return futuro.result()

    def cerrar(self):
        self.executor.shutdown(wait=True)
