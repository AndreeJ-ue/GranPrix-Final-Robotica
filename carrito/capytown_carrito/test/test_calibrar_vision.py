"""La herramienta de la fase 1 de punta a punta, con fotos sintéticas en una carpeta temporal."""
import math
from dataclasses import replace

import cv2
import numpy as np
import pytest

from capytown_carrito import calibrar_vision as cli
from capytown_carrito.core import config_vision as cfgv
from capytown_carrito.core import vision as v
from capytown_carrito.core.escena import render

TAM = (1280, 720)
CAM = v.Camara.desde_fov(*TAM, 70)
# "la realidad": tag mal medido con regla, cámara más atrás y algo inclinada
T_REAL, H_REAL = (0.392, -0.008, math.pi - math.radians(1.5)), 0.112
CAM_REAL = v.Montaje(x=0.095, z=0.10, cabeceo=math.radians(3))


def _guardar(carpeta, pose, n, desde=0):
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = f"dock1_dx{pose[0]:+.3f}_dy{pose[1]:+.3f}_th{math.degrees(pose[2]):+.1f}"
    for s in range(n):
        img = render(pose, T_dock_tag=T_REAL, altura_tag=H_REAL, montaje=CAM_REAL, cam=CAM, tam=TAM, semilla=desde + s)
        cv2.imwrite(str(carpeta / f"{nombre}_{s:03d}.png"), img)


def test_pose_del_nombre():
    assert cli.pose_del_nombre("dock1_dx+0.020_dy-0.030_th+5.0_007.png") == pytest.approx((0.02, -0.03, math.radians(5)))
    assert cli.pose_del_nombre("foto_001.png") == (0, 0, 0)


def test_imagen_gris_de_mensajes_ros():
    img = np.arange(12, dtype=np.uint8).reshape(2, 6)
    assert (cfgv.imagen_gris("mono8", 2, 6, 6, img.tobytes()) == img).all()
    bgr = np.dstack([img, img, img])
    assert (cfgv.imagen_gris("bgr8", 2, 6, 18, bgr.tobytes()) == img).all()
    yuyv = np.zeros((2, 12), np.uint8)
    yuyv[:, 0::2] = img
    assert (cfgv.imagen_gris("yuyv", 2, 6, 12, yuyv.tobytes()) == img).all()


def test_flujo_tag_cabeceo_tag_medir(tmp_path, capsys):
    cfg = cfgv.cargar()
    cfg["camara"] = {"K": CAM.K.ravel().tolist(), "D": [0.0] * 5, "ancho": TAM[0], "alto": TAM[1]}
    cfg["montaje"].update(x=0.10, z=0.10)            # lo medido con regla: 5 mm de error en x
    ruta = tmp_path / "vision.yaml"
    cfgv.guardar(cfg, ruta)

    _guardar(tmp_path / "cruz", (0, 0, 0), 5)
    for i, pose in enumerate([(0, 0, 0), (0, 0.03, math.radians(5)), (0, -0.03, math.radians(-5)), (0.02, 0, math.radians(6))]):
        _guardar(tmp_path / "poses", pose, 2, desde=10 * i)
    _guardar(tmp_path / "prueba", (0.015, -0.02, math.radians(3)), 20, desde=100)

    c = ["-c", str(ruta), "--dock", "1"]
    cli.main(["cabeceo", str(tmp_path / "poses"), *c])
    cal = cfgv.cargar(ruta)
    assert math.degrees(cal["montaje"]["cabeceo"]) == pytest.approx(3, abs=0.5)
    cli.main(["tag", str(tmp_path / "cruz"), *c])          # recalibrar el tag no debe empeorar nada
    cal = cfgv.cargar(ruta)

    capsys.readouterr()
    cli.main(["medir", str(tmp_path / "prueba"), *c, "--csv", str(tmp_path / "r.csv")])
    salida = capsys.readouterr().out
    assert "20/20 fotos medidas" in salida and "FASE 1: CUMPLE" in salida
    filas = (tmp_path / "r.csv").read_text(encoding="utf-8").splitlines()
    assert len(filas) == 21
    med = cfgv.medidores(cal, cfgv.camara(cal))[1]
    _, p, _ = med.medir(cv2.imread(str(next((tmp_path / "prueba").iterdir())), cv2.IMREAD_GRAYSCALE), dock=1)
    assert p[:2] == pytest.approx((0.015, -0.02), abs=0.005)
    assert math.degrees(p[2]) == pytest.approx(3, abs=0.8)
