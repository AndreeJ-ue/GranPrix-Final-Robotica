"""Captura con un video MJPG sintético en vez de la cámara: lectura, medición y reconexión."""
import math
import time

import cv2
import numpy as np
import pytest

from capytown_carrito.core import vision as v
from capytown_carrito.core.captura import Captura, jpeg_reducido
from capytown_carrito.core.escena import render

TAM = (1280, 720)
CAM = v.Camara.desde_fov(*TAM, 70)
MONT = v.Montaje(x=0.10, z=0.10)
POSE = (0.02, -0.015, math.radians(3))


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    ruta = tmp_path_factory.mktemp("video") / "tag.avi"
    w = cv2.VideoWriter(str(ruta), cv2.VideoWriter_fourcc(*"MJPG"), 30, TAM)
    assert w.isOpened()
    for s in range(15):
        gris = render(POSE, montaje=MONT, cam=CAM, tam=TAM, semilla=s)
        w.write(cv2.cvtColor(gris, cv2.COLOR_GRAY2BGR))
    w.release()
    return ruta


def test_lee_y_mide_desde_un_video_mjpg(video):
    cap = Captura(fuente=str(video), reintento=0.05).iniciar()
    try:
        c = cap.esperar(timeout=5)
        assert c is not None and c.imagen.shape == (720, 1280, 3)
        res = v.Medidor(CAM, MONT, (0.38, 0, math.pi)).medir(c.imagen, dock=1)
        assert res is not None, "el JPEG del video no debe impedir detectar el tag"
        _, p, _ = res
        assert p[:2] == pytest.approx(POSE[:2], abs=0.005)
        assert math.degrees(p[2]) == pytest.approx(3, abs=0.8)
        assert cap.esperar(timeout=5, despues_de=c.n).n > c.n          # siguen llegando cuadros
    finally:
        cap.detener()


def test_fuente_que_no_existe_no_rompe():
    cap = Captura(fuente="no_existe.avi", reintento=0.05).iniciar()
    try:
        assert cap.esperar(timeout=0.3) is None
        t_fin = time.time() + 5.0                # con la laptop cargada, OpenCV tarda en rendirse
        while cap.fallos < 1 and time.time() < t_fin:
            time.sleep(0.05)
        assert cap.fallos >= 1
    finally:
        cap.detener()


def test_jpeg_reducido_cumple_el_minimo_del_reto():
    img = np.zeros((720, 1280, 3), np.uint8)
    dec = cv2.imdecode(np.frombuffer(jpeg_reducido(img), np.uint8), cv2.IMREAD_COLOR)
    assert dec.shape[1] >= 640 and dec.shape[0] >= 480
