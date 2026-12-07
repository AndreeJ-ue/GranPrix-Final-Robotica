"""Visión con imágenes sintéticas de pose conocida. Sin cámara ni ROS.

Las imágenes salen de core/escena.py: tag 36h11 de 6 cm, cámara de 70° de campo, desenfoque leve
y ruido. Lo real será peor; esto comprueba la geometría y compara métodos y resoluciones.

Resultado que guía el diseño (grilla de 75 poses: ±3 cm, ±4 cm, ±6°):
    640x480  solvePnP           |dy| medio 1,23 cm   |dth| medio 1,83°
    640x480  ajuste en el piso  |dy| medio 0,71 cm   |dth| medio 1,04°
    1280x720 ajuste en el piso  |dy| medio 0,13 cm   |dth| medio 0,19°
"""
import itertools
import math
from dataclasses import replace

import numpy as np
import pytest

from capytown_carrito.core import vision as v
from capytown_carrito.core.escena import render

HD = (1280, 720)
CAM = v.Camara.desde_fov(*HD, 70)
CAM_VGA = v.Camara.desde_fov(640, 480, 70)
MONT = v.Montaje(x=0.10, z=0.10)
T_DOCK_TAG = (0.38, 0.0, math.pi)
GRILLA = [(dx, dy, math.radians(a)) for dx, dy, a in
          itertools.product((-0.03, 0, 0.03), (-0.04, -0.02, 0, 0.02, 0.04), (-6, -3, 0, 3, 6))]


def errores(poses, cam=CAM, tam=HD, medidor_kw=None, render_kw=None):
    """|error| (cm, cm, grados) de cada pose, una imagen con ruido distinto por pose."""
    med = v.Medidor(cam, **{"montaje": MONT, "T_dock_tag": T_DOCK_TAG, **(medidor_kw or {})})
    out = []
    for i, pose in enumerate(poses):
        res = med.medir(render(pose, montaje=MONT, cam=cam, tam=tam, semilla=i, **(render_kw or {})), dock=1)
        assert res is not None, pose
        p = res[1]
        out.append((abs(p[0] - pose[0]) * 100, abs(p[1] - pose[1]) * 100, abs(math.degrees(p[2] - pose[2]))))
    return np.array(out)


def test_carrito_en_dock_identidad():
    assert v.carrito_en_dock((0.38, 0.0, math.pi), T_DOCK_TAG) == pytest.approx((0, 0, 0), abs=1e-9)


def test_precision_en_hd_cumple_la_fase_1():
    e = errores(GRILLA)
    assert e[:, :2].mean(axis=0).max() < 0.3 and np.percentile(e[:, 1], 95) < 0.6      # cm
    assert e[:, 2].mean() < 0.4 and np.percentile(e[:, 2], 95) < 0.8                     # grados


def test_ajuste_en_el_piso_mejor_que_solvepnp_en_vga():
    """Con un tag chico visto de frente, el giro es lo peor medido y por el brazo de 38 cm se vuelve
    error lateral. Usar que el carrito va por el piso lo reduce; subir la resolución, más."""
    plano = errores(GRILLA[::3], CAM_VGA, (640, 480))
    pnp = errores(GRILLA[::3], CAM_VGA, (640, 480), {"en_plano": False})
    assert plano[:, 1].mean() < 0.75 * pnp[:, 1].mean()
    assert plano[:, 2].mean() < 0.75 * pnp[:, 2].mean()


def test_tag_a_otra_altura_sin_calibrar_se_rechaza():
    """El ajuste en el piso necesita la altura: si no calza, mejor no medir que medir mal."""
    med = v.Medidor(CAM, MONT, T_DOCK_TAG)
    assert med.medir(render((0.02, -0.01, 0.05), altura_tag=0.12, montaje=MONT, cam=CAM, tam=HD), dock=1) is None


def test_calibrar_tag_absorbe_regla_montaje_y_altura():
    """Tag pegado 1,5 cm más lejos, 1 cm a la izquierda, girado 2° y 1,5 cm más alto; cámara 1 cm más atrás."""
    T_real, h_real = (0.395, 0.01, math.pi + math.radians(2)), 0.115
    cam_real = replace(MONT, x=0.09)
    imgs = [render((0, 0, 0), T_dock_tag=T_real, altura_tag=h_real, montaje=cam_real, cam=CAM, tam=HD, semilla=s)
            for s in range(6)]
    esq = [v.detectar(i)[0][1] for i in imgs]
    sin_cal = v.Medidor(CAM, MONT, T_DOCK_TAG, altura_tag=h_real).medir(imgs[0], dock=1)[1]
    assert abs(sin_cal[0]) > 0.02                         # 2,5 cm de error de avance sin calibrar

    T_cal, h_cal = v.calibrar_tag(esq, (0, 0, 0), T_DOCK_TAG, 0.10, 0.06, CAM, MONT)
    med = v.Medidor(CAM, MONT, T_cal, altura_tag=h_cal)
    for i, pose in enumerate([(0.02, -0.015, math.radians(4)), (-0.03, 0.03, math.radians(-5))]):
        img = render(pose, T_dock_tag=T_real, altura_tag=h_real, montaje=cam_real, cam=CAM, tam=HD, semilla=50 + i)
        _, p, _ = med.medir(img, dock=1)
        assert p[:2] == pytest.approx(pose[:2], abs=0.005)
        assert math.degrees(p[2]) == pytest.approx(math.degrees(pose[2]), abs=0.8)


def test_cabeceo_mal_medido_y_su_calibracion():
    real = replace(MONT, cabeceo=math.radians(4))
    poses = [(0, 0, 0), (0, 0.03, math.radians(5)), (0, -0.03, math.radians(-5)), (0.02, 0.0, math.radians(6))]
    imgs = [render(p, montaje=real, cam=CAM, tam=HD, semilla=i) for i, p in enumerate(poses)]
    assert v.Medidor(CAM, MONT, T_DOCK_TAG).medir(imgs[1], dock=1) is None     # no calza: se nota
    obs = [(v.detectar(img)[0][1], p) for img, p in zip(imgs, poses)]
    cab, T, h = v.calibrar_cabeceo(obs, T_DOCK_TAG, 0.10, 0.06, CAM, MONT)
    assert math.degrees(cab) == pytest.approx(4, abs=0.5)
    assert T == pytest.approx(T_DOCK_TAG, abs=0.005) and h == pytest.approx(0.10, abs=0.005)


@pytest.mark.parametrize("giro", [0, 90, 180, 270])
def test_tag_pegado_girado_da_la_misma_pose(giro):
    """Los cubos del laboratorio traen los tags girados 180°: el orden de esquinas sale de la imagen."""
    pose = (0.02, -0.015, math.radians(3))
    img = render(pose, montaje=MONT, cam=CAM, tam=HD, giro_impreso=giro)
    _, p, _ = v.Medidor(CAM, MONT, T_DOCK_TAG).medir(img, dock=1)
    assert p[:2] == pytest.approx(pose[:2], abs=0.004)
    assert math.degrees(p[2]) == pytest.approx(3, abs=0.6)


def test_lectura_que_no_converge_se_descarta_sin_romper():
    med = v.Medidor(CAM, v.Montaje(x=0.10, z=0.10, cabeceo=math.radians(60)), T_DOCK_TAG)
    assert med.medir(render((0, 0, 0), montaje=MONT, cam=CAM, tam=HD), dock=1) is None


def test_ignora_otro_tag_y_sin_tag():
    img = render((0, 0, 0), tag_id=2, montaje=MONT, cam=CAM, tam=HD)
    med = v.Medidor(CAM, MONT, T_DOCK_TAG)
    assert med.medir(img, dock=1) is None
    assert med.medir(img, dock=2) is not None
    assert med.medir(np.full((720, 1280), 170, np.uint8)) is None


def test_promediar_resiste_una_lectura_mala():
    buenas = [(0.010, -0.005, 0.02)] * 4
    assert v.promediar(buenas + [(0.30, 0.20, 1.0)]) == pytest.approx((0.010, -0.005, 0.02))
    cerca_de_pi = [(0, 0, math.pi - 0.01), (0, 0, -math.pi + 0.01), (0, 0, math.pi - 0.01)]
    assert v.promediar(cerca_de_pi)[2] == pytest.approx(math.pi - 0.01)


def test_config_en_plano_se_puede_apagar():
    from capytown_carrito.core import config_vision as cvz
    cfg = cvz.cargar()
    cam = cvz.camara(cfg, 1280, 720)
    assert all(m.en_plano for m in cvz.medidores(cfg, cam).values())
    cfg["en_plano"] = False
    assert not any(m.en_plano for m in cvz.medidores(cfg, cam).values())
