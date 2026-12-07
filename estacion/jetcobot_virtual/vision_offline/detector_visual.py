"""Reconocimiento visual de imagenes offline.
No utiliza camaras, actuadores ni conexiones al robot.
"""

import cv2
import numpy as np

DICCIONARIO = cv2.aruco.getPredefinedDictionary(
    cv2.aruco.DICT_APRILTAG_36h11
)

DETECTOR = cv2.aruco.ArucoDetector(
    DICCIONARIO,
    cv2.aruco.DetectorParameters()
)

# Correspondencia provisional para pruebas sinteticas.
PIEZAS = {1: "A", 2: "B", 3: "C"}


def generar_imagen(tag_id):
    imagen = np.full((480, 640), 255, dtype=np.uint8)

    marcador = cv2.aruco.generateImageMarker(
        DICCIONARIO, tag_id, 160
    )

    imagen[160:320, 240:400] = marcador

    return imagen


def detectar(imagen):
    if imagen is None or imagen.size == 0:
        return {"ok": False, "error": "IMAGEN_INVALIDA"}

    esquinas, ids, _ = DETECTOR.detectMarkers(imagen)

    if ids is None or np.asarray(ids).size == 0:
        return {"ok": False, "error": "SIN_MARCADOR"}

    if len(ids) != 1:
        return {"ok": False, "error": "MULTIPLES_MARCADORES"}

    tag_id = int(np.asarray(ids).reshape(-1)[0])

    if tag_id not in PIEZAS:
        return {
            "ok": False,
            "id": tag_id,
            "error": "ID_DESCONOCIDO"
        }

    return {
        "ok": True,
        "id": tag_id,
        "pieza": PIEZAS[tag_id],
        "modo": "VISION_SINTETICA_OFFLINE"
    }
