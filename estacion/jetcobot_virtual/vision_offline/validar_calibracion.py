"""Validacion matematica de matrices offline.
No genera objetivos ni controla hardware.
"""

import numpy as np
import json
from pathlib import Path

ruta = Path(__file__).resolve().parent


def validar_matriz(T):
    T = np.asarray(T, dtype=float)

    if T.shape != (4, 4):
        return {
            "valida": False,
            "error": "DIMENSION_INVALIDA"
        }

    if not np.isfinite(T).all():
        return {
            "valida": False,
            "error": "VALORES_NO_FINITOS"
        }

    R = T[:3, :3]

    error_ortogonalidad = float(
        np.linalg.norm(R.T @ R - np.eye(3))
    )

    determinante = float(np.linalg.det(R))

    fila_valida = bool(
        np.allclose(T[3], [0, 0, 0, 1])
    )

    valida = bool(
        error_ortogonalidad < 1e-5
        and abs(determinante - 1) < 1e-5
        and fila_valida
    )

    return {
        "valida": valida,
        "error_ortogonalidad": error_ortogonalidad,
        "determinante": determinante,
        "fila_homogenea_valida": fila_valida,
        "precision_experimental_verificada": False
    }


def evaluar():
    identidad = np.eye(4)

    escalada = np.eye(4)
    escalada[0, 0] = 2

    reflejada = np.eye(4)
    reflejada[0, 0] = -1

    fila_invalida = np.eye(4)
    fila_invalida[3, 3] = 0

    no_finita = np.eye(4)
    no_finita[0, 0] = np.nan

    casos = [
        ("identidad", identidad, True),
        ("escalado", escalada, False),
        ("reflexion", reflejada, False),
        ("fila_invalida", fila_invalida, False),
        ("dimension_invalida", np.eye(3), False),
        ("valor_no_finito", no_finita, False)
    ]

    registros = []

    for nombre, matriz, esperado in casos:
        resultado = validar_matriz(matriz)
        correcto = resultado["valida"] == esperado

        registros.append({
            "caso": nombre,
            "esperado": esperado,
            "resultado": resultado,
            "correcto": correcto
        })

        print(
            nombre,
            "|", "OK" if correcto else "FALLO"
        )

    informe = {
        "modo": "VALIDACION_MATEMATICA_SINTETICA",
        "total": len(registros),
        "correctos": sum(
            r["correcto"] for r in registros
        ),
        "calibracion_fisica_verificada": False,
        "registros": registros
    }

    (ruta / "evidencias" /
        "validacion_calibracion.json").write_text(
        json.dumps(informe, indent=4)
    )

    print("\nTOTAL:", informe["total"])
    print("CORRECTOS:", informe["correctos"])
    print("EVIDENCIA GUARDADA")


if __name__ == "__main__":
    evaluar()
