"""Analisis de secuencias de imagenes sinteticas.
Exclusivamente offline, sin control de hardware.
"""

import json
import numpy as np
from pathlib import Path
from detector_visual import generar_imagen, detectar

ruta = Path(__file__).resolve().parent


def evaluar_secuencia(imagenes):
    resultados = [detectar(img) for img in imagenes]

    if not resultados:
        return {
            "consistente": False,
            "motivo": "SECUENCIA_VACIA"
        }

    if not all(r.get("ok") for r in resultados):
        return {
            "consistente": False,
            "motivo": "DETECCION_INVALIDA",
            "resultados": resultados
        }

    ids = {r["id"] for r in resultados}

    return {
        "consistente": len(ids) == 1,
        "motivo": (
            "IDENTIDAD_CONSTANTE"
            if len(ids) == 1
            else "CAMBIO_DE_IDENTIDAD"
        ),
        "ids": sorted(ids),
        "resultados": resultados
    }


def evaluar():
    a = generar_imagen(1)
    b = generar_imagen(2)
    c = generar_imagen(3)
    desconocido = generar_imagen(4)
    vacia = np.full((480, 640), 255, dtype=np.uint8)

    multiple = vacia.copy()
    multiple[80:240, 80:240] = a[160:320, 240:400]
    multiple[240:400, 400:560] = b[160:320, 240:400]

    casos = [
        ("identidad_A", [a, a, a], True),
        ("identidad_B", [b, b, b], True),
        ("identidad_C", [c, c, c], True),
        ("cambio_AB", [a, a, b], False),
        ("cambio_BC", [b, c, b], False),
        ("perdida_tag", [a, vacia, a], False),
        ("tag_desconocido", [desconocido], False),
        ("multiples_tags", [multiple], False),
        ("secuencia_vacia", [], False)
    ]

    registros = []

    for nombre, imagenes, esperado in casos:
        resultado = evaluar_secuencia(imagenes)
        correcto = resultado["consistente"] == esperado

        registros.append({
            "caso": nombre,
            "esperado": esperado,
            "resultado": resultado,
            "correcto": correcto
        })

        print(
            nombre,
            "|", resultado["motivo"],
            "|", "OK" if correcto else "FALLO"
        )

    informe = {
        "modo": "ANALISIS_SINTETICO_OFFLINE",
        "total": len(registros),
        "correctos": sum(
            r["correcto"] for r in registros
        ),
        "registros": registros
    }

    (ruta / "evidencias" /
        "consistencia_visual.json").write_text(
            json.dumps(informe, indent=4)
        )

    print("\nTOTAL:", informe["total"])
    print("CORRECTOS:", informe["correctos"])
    print("EVIDENCIA GUARDADA")


if __name__ == "__main__":
    evaluar()
