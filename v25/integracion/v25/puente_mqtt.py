"""Recepcion MQTT de laboratorio exclusivamente virtual.
Sin ROS, motores ni control de movimiento.
"""

import json
from math import isfinite

def validar_mensaje(payload):
    datos = json.loads(payload)

    if not isinstance(datos, dict):
        raise ValueError("Formato invalido")

    if type(datos.get("v")) is not int or datos["v"] != 1:
        raise ValueError("Version incompatible")

    ts = datos.get("ts")

    if type(ts) not in (int, float) or not isfinite(ts):
        raise ValueError("Timestamp invalido")

    return datos

def interpretar_estado(topico, payload):
    datos = validar_mensaje(payload)
    partes = topico.split("/")

    if (
        len(partes) != 4
        or partes[:2] != ["granprix", "estacion"]
        or partes[2] not in ("1", "2", "3", "4")
        or partes[3] != "estado"
    ):
        raise ValueError("Topico invalido")

    estado = datos.get("estado")

    if estado not in (
        "LIBRE", "ESPERANDO", "CAMBIANDO",
        "LISTA", "OFFLINE"
    ):
        raise ValueError("Estado desconocido")

    return int(partes[2]), estado
