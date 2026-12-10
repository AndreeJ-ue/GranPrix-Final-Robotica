"""Las 4 estaciones de estacion_brazo.py con el brazo simulado (responden ok tras --t-cambio s).

Sirve para probar la cadena completa sin brazos: Race Control + broker + carrito (real o
herramientas/carrera_laptop.py --sin-estaciones) + estas 4 estaciones.

    python estacion/brazo_mqtt/estaciones_simuladas.py --broker localhost --t-cambio 6
"""
import argparse
import time

from estacion_brazo import Estacion, _cliente

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--broker", default="localhost")
    ap.add_argument("--puerto", type=int, default=1883)
    ap.add_argument("--t-cambio", type=float, default=6.0)
    ap.add_argument("--estaciones", default="1,2,3,4")
    ap.add_argument("--equipo", type=int, default=5)
    a = ap.parse_args()
    est = [Estacion(n=int(n), broker=a.broker, puerto=a.puerto, simular=a.t_cambio, equipos=(a.equipo,))
           for n in a.estaciones.split(",")]
    for e in est:
        e.iniciar()

    def llego_brazo(_cl, _u, m):
        """Un brazo real se anunció (arranque_brazo.py): su estación simulada se apaga."""
        if not m.topic.startswith("eq05/brazo/"):        # amqtt a veces entrega tópicos no pedidos
            return
        n = int(m.topic.rsplit("/", 1)[1])
        for e in [x for x in est if x.n == n]:
            est.remove(e)
            print(f"E{n}: llegó el brazo real, apago la simulada", flush=True)
            e._vivo.clear()
            e.cl.will_clear()
            e.cl.disconnect()
            # sin publicar OFFLINE: el estado ya lo publica el brazo

    vigia = _cliente(f"vigia-eq05-{int(time.time())}")
    vigia.on_connect = lambda cl, *_: cl.subscribe("eq05/brazo/+")
    vigia.on_message = llego_brazo
    vigia.connect_async(a.broker, a.puerto, keepalive=10)
    vigia.loop_start()
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        for e in est:
            e.detener()
