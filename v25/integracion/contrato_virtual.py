"""Validacion de respuestas de laboratorio.
Sin ROS, movimiento ni hardware.
"""

from math import isfinite
from estacion.estrategia import ResultadoCambio, ROLES

def convertir(dock, respuesta, equipo=1):
    if type(dock) is not int or dock not in ROLES:
        raise ValueError("Estacion invalida")

    if not isinstance(respuesta, dict):
        raise ValueError("Respuesta invalida")

    if type(respuesta.get("equipo")) is not int:
        raise ValueError("Equipo invalido")

    if respuesta["equipo"] != equipo:
        raise ValueError("Equipo incorrecto")

    if respuesta.get("ok") is not True:
        raise ValueError("Intercambio rechazado")

    if "pieza_dejo" not in respuesta:
        raise ValueError("Falta pieza")

    pieza = respuesta["pieza_dejo"]
    tiempo = respuesta.get("t_cambio")

    if pieza != ROLES[dock][1]:
        raise ValueError("Pieza incorrecta")

    if type(tiempo) not in (int, float):
        raise ValueError("Tiempo invalido")

    if not isfinite(tiempo) or not 0 < tiempo <= 10:
        raise ValueError("Tiempo fuera de rango")

    return ResultadoCambio(True, pieza, tiempo)
