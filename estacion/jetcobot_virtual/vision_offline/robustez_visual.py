"""Evaluacion de imagenes sinteticas offline."""

import cv2
import numpy as np
import json
from pathlib import Path
from detector_visual import generar_imagen, detectar

ruta = Path(__file__).resolve().parent
rng = np.random.default_rng(42)


def variantes(imagen):
    h, w = imagen.shape

    rotacion = cv2.getRotationMatrix2D(
        (w / 2, h / 2), 25, 1
    )

    return {
        "original": imagen,
        "rotacion_25": cv2.warpAffine(
            imagen, rotacion, (w, h),
            borderValue=255
        ),
        "baja_iluminacion": (
            imagen.astype(float) * 0.45
        ).astype(np.uint8),
        "ruido_leve": np.clip(
            imagen.astype(float) +
            rng.normal(0, 10, imagen.shape),
            0, 255
        ).astype(np.uint8),
        "ruido_medio": np.clip(
            imagen.astype(float) +
            rng.normal(0, 25, imagen.shape),
            0, 255
        ).astype(np.uint8),
        "desenfoque": cv2.GaussianBlur(
            imagen, (7, 7), 0
        )
    }


def evaluar():
    registros = []

    for tag_id in [1, 2, 3, 4]:
        original = generar_imagen(tag_id)

        for nombre, imagen in variantes(original).items():
            resultado = detectar(imagen)

            if tag_id in [1, 2, 3]:
                correcto = (
                    resultado.get("ok") is True
                    and resultado.get("id") == tag_id
                )
            else:
                correcto = (
                    resultado.get("ok") is False
                    and resultado.get("id") == tag_id
                    and resultado.get("error") == "ID_DESCONOCIDO"
                )

            registros.append({
                "tag_esperado": tag_id,
                "condicion": nombre,
                "resultado": resultado,
                "correcto": correcto
            })

            cv2.imwrite(
                str(ruta / "imagenes" /
                    f"tag_{tag_id}_{nombre}.png"),
                imagen
            )

            print(
                f"ID {tag_id} | {nombre:20} |",
                "CORRECTO" if correcto else "FALLO"
            )

    informe = {
        "modo": "SINTETICO_OFFLINE",
        "total": len(registros),
        "correctos": sum(
            r["correcto"] for r in registros
        ),
        "registros": registros
    }

    (ruta / "evidencias" / "robustez_visual.json").write_text(
        json.dumps(informe, indent=4)
    )

    print("\nTOTAL:", informe["total"])
    print("CORRECTOS:", informe["correctos"])
    print("EVIDENCIA GUARDADA")

    return informe


if __name__ == "__main__":
    evaluar()
