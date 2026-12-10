"""Publica la hora de esta máquina en eq05/hora cada 1 s: los brazos la usan para poner bien sus ts.

Correr en la misma máquina que Race Control:  py herramientas/hora_mqtt.py
"""
import argparse
import json
import time

import paho.mqtt.client as mqtt

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--broker", default="127.0.0.1")
    ap.add_argument("--puerto", type=int, default=1883)
    a = ap.parse_args()
    cl = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="eq05-hora")
    cl.connect_async(a.broker, a.puerto, keepalive=10)
    cl.loop_start()
    while True:
        cl.publish("eq05/hora", json.dumps({"ts": time.time()}))
        time.sleep(1.0)
