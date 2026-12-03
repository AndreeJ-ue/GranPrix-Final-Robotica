
"""Servicio de presencia MQTT para cuatro estaciones virtuales.
Exclusivamente para laboratorio local, sin hardware.
"""

import json
import time
import threading

HOST = "127.0.0.1"
PORT = 18883
ESTACIONES = (1, 2, 3, 4)
INTERVALO = 1.0


def topico_estado(numero):
    if type(numero) is not int or numero not in ESTACIONES:
        raise ValueError("Estacion invalida")

    return f"granprix/estacion/{numero}/estado"


def mensaje_estado(estado):
    if estado not in ("LIBRE", "OFFLINE"):
        raise ValueError("Estado invalido")

    return json.dumps({
        "v": 1,
        "ts": time.time(),
        "estado": estado
    })


class EstacionVirtual:

    def __init__(self, numero):
        import paho.mqtt.client as mqtt
        self._mqtt = mqtt
        self.numero = numero
        self.topico = topico_estado(numero)
        self.conectado = threading.Event()

        self.cliente = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"capytown-estacion-{numero}"
        )

        self.cliente.username_pw_set(f"estacion{numero}")

        self.cliente.will_set(
            self.topico,
            mensaje_estado("OFFLINE"),
            qos=1,
            retain=True
        )

        self.cliente.on_connect = self.al_conectar
        self.cliente.on_disconnect = self.al_desconectar

    def al_conectar(self, client, userdata, flags,
                    reason_code, properties):

        if not reason_code.is_failure:
            self.conectado.set()
            print(f"E{self.numero}: CONECTADA", flush=True)

    def al_desconectar(self, client, userdata, flags,
                       reason_code, properties):

        self.conectado.clear()
        print(f"E{self.numero}: DESCONECTADA", flush=True)

    def iniciar(self):
        self.cliente.connect(HOST, PORT, keepalive=2)
        self.cliente.loop_start()

        if not self.conectado.wait(timeout=5):
            raise RuntimeError(
                f"E{self.numero}: conexion no confirmada"
            )

    def publicar_estado(self, estado="LIBRE"):
        if not self.conectado.is_set():
            return False

        info = self.cliente.publish(
            self.topico,
            mensaje_estado(estado),
            qos=1,
            retain=True
        )

        if info.rc != self._mqtt.MQTT_ERR_SUCCESS:
            return False

        info.wait_for_publish(timeout=2)
        return info.is_published()

    def cerrar(self):
        try:
            if self.conectado.is_set():
                self.publicar_estado("OFFLINE")
        finally:
            self.cliente.disconnect()
            self.cliente.loop_stop()


def main():
    estaciones = []

    print("CAPYTOWN - ESTACIONES VIRTUALES")
    print(f"Broker local: {HOST}:{PORT}")
    print("Modo simulacion, sin hardware")

    try:
        for numero in ESTACIONES:
            estacion = EstacionVirtual(numero)
            estaciones.append(estacion)
            estacion.iniciar()

        while True:
            for estacion in estaciones:
                if estacion.publicar_estado():
                    print(
                        f"E{estacion.numero}: LIBRE",
                        flush=True
                    )

            time.sleep(INTERVALO)

    except KeyboardInterrupt:
        print("\nFinalizando estaciones...")

    finally:
        for estacion in estaciones:
            estacion.cerrar()


if __name__ == "__main__":
    main()

