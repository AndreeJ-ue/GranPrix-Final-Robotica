
"""Integracion MQTT de cuatro estaciones virtuales.
Broker de laboratorio: 127.0.0.1:18883.
Sin hardware fisico.
"""

import uuid
import json

from carrito.comunicacion_mqtt import (
    ClienteLocal,
    preparar,
    solicitud,
    PoseDock,
    mensaje,
    estacion_topico,
    carrito_topico,
)


def main():
    token = uuid.uuid4().hex[:10]
    equipo = 1
    pieza = None
    esperadas = (None, "A", "B", "C", None)
    clientes = []
    tiempo_total = 0

    print("CAPYTOWN - INTEGRACION MQTT")
    print("Broker de laboratorio: 18883")
    print("Modo simulacion")
    print("-" * 45)

    try:
        race = ClienteLocal("lab-race-" + token)
        clientes.append(race)

        turno_t = carrito_topico(equipo, "turno")

        resultados = [
            estacion_topico(n, "resultado")
            for n in range(1, 5)
        ]

        car = ClienteLocal(
            "lab-car-" + token,
            [turno_t] + resultados
        )
        clientes.append(car)

        race.enviar(
            turno_t,
            mensaje(
                autorizado=True,
                tanda="laboratorio"
            )
        )

        if car.recibir(turno_t).get("autorizado") is not True:
            raise RuntimeError("Sin autorizacion")

        for dock in range(1, 5):

            supervisor, controles = preparar(
                dock, equipo
            )

            req_t = estacion_topico(
                dock, "solicitud"
            )

            res_t = estacion_topico(
                dock, "resultado"
            )

            est = ClienteLocal(
                f"lab-est-{dock}-{token}",
                [t for t, _ in controles] + [req_t]
            )

            clientes.append(est)

            for t, m in controles:
                race.enviar(t, m)
                supervisor.control(t, est.recibir(t))

            peticion = solicitud(
                equipo,
                dock,
                PoseDock(0, 0, 0),
                pieza
            )

            car.enviar(req_t, peticion)

            recibida = est.recibir(req_t)

            resultado = supervisor.atender(recibida)

            est.enviar(res_t, resultado)

            respuesta = car.recibir(res_t)

            if not respuesta["ok"]:
                raise RuntimeError(
                    f"E{dock}: solicitud rechazada"
                )

            if respuesta["equipo"] != equipo:
                raise RuntimeError("Equipo incorrecto")

            anterior = pieza
            pieza = respuesta["pieza_dejo"]

            if pieza != esperadas[dock]:
                raise RuntimeError(
                    f"E{dock}: pieza incorrecta"
                )

            tiempo_total += respuesta["t_cambio"]

            print(
                f"E{dock}: "
                f"{anterior or 'VACIO'} -> "
                f"{pieza or 'VACIO'} | MQTT OK"
            )

            print(json.dumps(respuesta))

        print("-" * 45)
        print(f"Tiempo logico total: {tiempo_total} s")
        print("ESTACIONES VALIDADAS: 4/4")
        print("INTEGRACION MQTT COMPLETA OK")

    finally:
        for cliente in reversed(clientes):
            cliente.cerrar()


if __name__ == "__main__":
    main()

