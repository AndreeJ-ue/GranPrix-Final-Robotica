"""Las 4 estaciones de estacion_brazo.py con el brazo simulado (responden ok tras --t-cambio s).

Sirve para probar la cadena completa sin brazos: Race Control + broker + carrito (real o
herramientas/carrera_laptop.py --sin-estaciones) + estas 4 estaciones.

    python estacion/brazo_mqtt/estaciones_simuladas.py --broker localhost --t-cambio 6
"""
import argparse
import time

from estacion_brazo import Estacion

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
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        for e in est:
            e.detener()
