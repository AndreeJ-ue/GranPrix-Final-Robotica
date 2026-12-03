"""Monitor informativo de comunicaciones virtuales.
Sin ROS, actuadores ni autorizacion de movimiento.
"""

import time
from integracion.watchdog_simulado import SupervisorVirtual
from carrito.comunicacion_mqtt import ClienteLocal
from carrito.puente_mqtt import interpretar_estado
import queue
import uuid
import json

def main():
    monitor = SupervisorVirtual(limite=1.5)

    cliente = ClienteLocal(
        "vigilante-lab-" + uuid.uuid4().hex[:10],
        ["granprix/estacion/+/estado"]
    )

    monitor.conexion(True)

    try:
        limite = time.monotonic() + 10

        while time.monotonic() < limite:
            try:
                topico, payload = cliente.q.get(timeout=.1)

                n, estado = interpretar_estado(
                    topico, payload
                )

                monitor.recibir(
                    n, time.monotonic(), estado
                )

            except queue.Empty:
                pass

            except ValueError:
                pass

        print(json.dumps(
            monitor.resumen(), indent=4
        ))

        print("MONITOR DE RED VIRTUAL: OK")

    finally:
        monitor.conexion(False)
        cliente.cerrar()

if __name__ == "__main__":
    main()
