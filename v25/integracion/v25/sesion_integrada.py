"""Integracion logica de laboratorio.
Sin ROS, motores ni hardware.
"""

import uuid
from time import monotonic, sleep
from datetime import datetime
from pathlib import Path

from carrito.comunicacion_mqtt import (
    ClienteLocal, preparar, solicitud,
    PoseDock, estacion_topico, ROLES
)
from integracion.v25.servicio_logico import ServicioLogico
from integracion.adaptador_virtual import AdaptadorVirtual
from integracion.registro_mqtt_virtual import RegistroMQTTVirtual

def main():
    token = uuid.uuid4().hex[:10]
    ruta = Path("evidencias/fase24") / (
        "sesion_integrada_" +
        datetime.now().strftime("%Y%m%d_%H%M%S")
    )

    registro = RegistroMQTTVirtual(ruta / "mensajes.csv")
    servicios = {}
    clientes = []
    adaptador = AdaptadorVirtual()
    pieza = None
    total = 0
    inicio = monotonic()

    try:
        for n in ROLES:
            servicios[n] = ServicioLogico(n)

        car = ClienteLocal(
            "integrado-car-" + token,
            [estacion_topico(n,"resultado") for n in ROLES]
        )
        clientes.append(car)

        estaciones = {}

        for n in ROLES:
            req = estacion_topico(n,"solicitud")
            e = ClienteLocal(
                f"integrado-est-{n}-{token}", [req]
            )
            clientes.append(e)
            estaciones[n] = e

            _, controles = preparar(n,1)

            for t,m in controles:
                servicios[n].consultar("control",(t,m))

        def intercambio(n,p):
            req = estacion_topico(n,"solicitud")
            res = estacion_topico(n,"resultado")

            datos = solicitud(1,n,PoseDock(0,0,0),p)

            car.enviar(req,datos)
            registro.registrar("TX",req,datos)

            recibido = estaciones[n].recibir(req)

            resultado = servicios[n].consultar(
                "solicitud",recibido
            )

            estaciones[n].enviar(res,resultado)

            respuesta = car.recibir(res)
            registro.registrar("RX",res,respuesta)

            return respuesta

        for vuelta in range(1,5):
            for n in ROLES:
                adaptador.solicitar(
                    n, lambda n=n,p=pieza: intercambio(n,p)
                )

                plazo = monotonic() + 5

                while True:
                    resultado = adaptador.consultar()

                    if resultado is not None:
                        break

                    if monotonic() >= plazo:
                        raise TimeoutError("Sesion interrumpida")

                    sleep(.01)

                assert resultado.ok
                pieza = resultado.pieza_dejo
                total += 1

                print(f"V{vuelta} E{n}: INTERCAMBIO OK")

            assert pieza is None

        for n,s in servicios.items():
            print("ESTACION:",s.consultar("resumen"))

        assert total == 16

        print("==============================")
        print("INTERCAMBIOS:",total)
        print("DURACION:",round(monotonic()-inicio,3))
        print("EVIDENCIAS:",ruta)
        print("SESION LOGICA MQTT INTEGRADA: OK")

    finally:
        adaptador.cerrar()

        for c in reversed(clientes):
            c.cerrar()

        for s in servicios.values():
            s.cerrar()

if __name__ == "__main__":
    main()
