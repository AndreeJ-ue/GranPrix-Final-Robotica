"""Imágenes sintéticas del tag vistas desde el carrito en una pose conocida (para pruebas).

Dibuja el AprilTag con su margen blanco sobre un plano vertical y lo proyecta con la cámara.
Sirve para comprobar `vision.py` sin carrito y para ver qué tan sensible es la pose a cada medida.
"""
import math

import cv2
import numpy as np

from .vision import Camara, Montaje, diccionario, esquinas_tag_en_base, proyectar_base

CELDAS = 8            # 36h11: 6x6 de datos + borde negro
MARGEN = 2            # celdas blancas alrededor


def imagen_tag(tag_id, px_celda=30):
    lado = CELDAS * px_celda
    if hasattr(cv2.aruco, "generateImageMarker"):
        tag = cv2.aruco.generateImageMarker(diccionario(), tag_id, lado)
    else:
        tag = cv2.aruco.drawMarker(diccionario(), tag_id, lado)
    m = MARGEN * px_celda
    return np.pad(tag, m, constant_values=255)


def render(dock_pose, tag_id=1, T_dock_tag=(0.38, 0.0, math.pi), altura_tag=0.10, lado=0.06,
           cam=None, montaje=None, tam=(640, 480), ruido=2.0, semilla=0, giro_impreso=0):
    """Imagen en gris de lo que ve el carrito parado en `dock_pose` = (dx, dy, dth) del dock."""
    cam = cam or Camara.desde_fov(tam[0], tam[1], 70)
    montaje = montaje or Montaje()
    medio = lado / 2 * (CELDAS + 2 * MARGEN) / CELDAS           # incluye el margen blanco
    proy = proyectar_base(esquinas_tag_en_base(dock_pose, T_dock_tag, altura_tag, medio), cam, montaje)
    tag = np.rot90(imagen_tag(tag_id), k=giro_impreso // 90).copy()    # tag pegado girado
    n = tag.shape[0]
    H = cv2.getPerspectiveTransform(np.float32([[-.5, -.5], [n - .5, -.5], [n - .5, n - .5], [-.5, n - .5]]), np.float32(proy))
    img = cv2.warpPerspective(tag, H, tam, flags=cv2.INTER_LINEAR, borderValue=170)
    img = cv2.GaussianBlur(img, (3, 3), 0.6)
    if ruido:
        rng = np.random.default_rng(semilla)
        img = np.clip(img + rng.normal(0, ruido, img.shape), 0, 255).astype(np.uint8)
    return img
