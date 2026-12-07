"""Auditoria de identidad en inventarios sinteticos.
No controla hardware ni autoriza movimientos.
"""

import json
import numpy as np
from pathlib import Path
from detector_visual import generar_imagen, detectar

ruta = Path(__file__).resolve().parent


def comparar_identidad(imagen, pieza_registrada):
    resultado = detectar(imagen)

    coincide = (
        resultado.get("ok") is True
        and resultado.get("pieza") == pieza_registrada
    )

    return {
        "pieza_registrada": pieza_registrada,
        "pieza_detectada": resultado.get("pieza"),
        "coincide": coincide,
        "deteccion": resultado,
        "modo": "AUDITORIA_SINTETICA_OFFLINE"
    }


def evaluar():
    inventarios = {
        "E1": ["A"] * 4,
        "E2": ["B"] * 4,
        "E3": ["C"] * 4,
        "E4": []
    }

    registros = []

    for estacion, piezas in inventarios.items():
        for numero, pieza in enumerate(piezas, 1):
            tag_id = {"A": 1, "B": 2, "C": 3}[pieza]

            resultado = comparar_identidad(
                generar_imagen(tag_id), pieza
            )

            registros.append({
                "estacion": estacion,
                "numero": numero,
                "resultado": resultado,
                "correcto": resultado["coincide"]
            })

    casos_invalidos = [
        ("pieza_incorrecta", generar_imagen(2), "A"),
        ("id_desconocido", generar_imagen(4), "B"),
        ("sin_marcador", np.full(
            (480, 640), 255, dtype=np.uint8
        ), "C")
    ]

    for nombre, imagen, pieza in casos_invalidos:
        resultado = comparar_identidad(imagen, pieza)

        registros.append({
            "estacion": "PRUEBA",
            "caso": nombre,
            "resultado": resultado,
            "correcto": not resultado["coincide"]
        })

    informe = {
        "modo": "AUDITORIA_SINTETICA_OFFLINE",
        "total": len(registros),
        "correctos": sum(
            r["correcto"] for r in registros
        ),
        "inventarios": inventarios,
        "registros": registros,
        "validacion_fisica": False
    }

    (ruta / "evidencias" /
        "integracion_visual.json").write_text(
        json.dumps(informe, indent=4)
    )

    for r in registros:
        print(
            r["estacion"],
            r.get("caso", r.get("numero")),
            "|", "OK" if r["correcto"] else "FALLO"
        )

    print("\nTOTAL:", informe["total"])
    print("CORRECTOS:", informe["correctos"])
    print("EVIDENCIA GUARDADA")


if __name__ == "__main__":
    evaluar()
