"""Servicio de laboratorio por entrada y salida estandar.
Exclusivamente datos ficticios y evaluaciones offline.
"""
import sys
import json
from .sesion_offline import SesionOffline


def main():
    sesion = SesionOffline()

    for linea in sys.stdin:
        try:
            mensaje = json.loads(linea)

            respuesta = sesion.evaluar(
                mensaje["solicitud"],
                mensaje["resultado_simulado"]
            )

        except (ValueError, KeyError, TypeError):
            respuesta = {
                "ok": False,
                "error": "MENSAJE_INVALIDO"
            }

        print(json.dumps(respuesta), flush=True)


if __name__ == "__main__":
    main()
