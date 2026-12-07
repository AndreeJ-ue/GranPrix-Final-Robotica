import json
import cv2
import numpy as np
from pathlib import Path
from detector_visual import generar_imagen, detectar

ruta = Path(__file__).resolve().parent
resultados = []

for tag_id in [1, 2, 3, 4]:
    imagen = generar_imagen(tag_id)

    cv2.imwrite(
        str(ruta / "imagenes" / f"tag_{tag_id}.png"),
        imagen
    )

    resultado = detectar(imagen)
    resultados.append(resultado)
    print("TAG", tag_id, resultado)

vacia = np.full((480, 640), 255, dtype=np.uint8)
resultado = detectar(vacia)
resultados.append(resultado)
print("SIN TAG:", resultado)

(ruta / "evidencias" / "deteccion_inicial.json").write_text(
    json.dumps(resultados, indent=4)
)

print("\nEVIDENCIA GUARDADA")
