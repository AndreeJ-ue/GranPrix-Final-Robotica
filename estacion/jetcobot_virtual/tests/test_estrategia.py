"""Pruebas sin hardware ni broker:  cd estacion/app_equipo && python -m pytest tests"""
import math

import pytest

from app_equipo import EstrategiaCambio, Geometria, PoseDock
from app_equipo.brazo import BrazoSimulado
from app_equipo.estrategia import cuna_en_brazo

G = Geometria()


def test_cuna_nominal_a_18_cm():
    x, y, _ = cuna_en_brazo(PoseDock(0, 0, 0), G)
    assert math.hypot(x, y) == pytest.approx(0.18)


@pytest.mark.parametrize("dx,dy,dth", [(0.04, 0, 0), (-0.04, 0, 0), (0, 0.04, 0), (0, -0.04, 0),
                                       (0.028, 0.028, 6), (-0.028, -0.028, -6)])
def test_cuna_en_14_a_22_cm_con_error_maximo(dx, dy, dth):
    x, y, _ = cuna_en_brazo(PoseDock(dx, dy, dth), G)
    assert 0.14 - 1e-3 <= math.hypot(x, y) <= 0.22 + 0.012   # 6° giran la cuna ~1 cm más lejos


def test_compensa_el_giro_en_grados():
    _, _, yaw = cuna_en_brazo(PoseDock(0, 0, 5.0), G)
    assert yaw == pytest.approx(math.radians(5.0))


@pytest.mark.parametrize("trae,deja,cerrar", [(None, "A", 1), ("A", "B", 2), ("B", "C", 2), ("C", None, 1)])
def test_cada_rol(trae, deja, cerrar):
    brazo = BrazoSimulado()
    r = EstrategiaCambio(brazo, reloj=lambda: brazo.tiempo).cambiar(PoseDock(0.01, -0.01, 2), trae)
    assert r.ok and r.pieza_dejo == deja and r.error is None
    assert sum(1 for o in brazo.ordenes if o[0] == "cerrar") == cerrar
    assert not brazo.sosteniendo


def _t(trae, v, z_seguro):
    brazo = BrazoSimulado(v_lineal=v)
    g = Geometria(z_seguro=z_seguro)
    return EstrategiaCambio(brazo, g, reloj=lambda: brazo.tiempo).cambiar(PoseDock(0, 0, 0), trae).t_cambio


def test_e1_y_e4_caben_en_5_s_con_brazo_a_020():
    """E1 y E4 hacen una sola toma y entrega. Modelo sin la latencia de cada orden al brazo."""
    assert _t(None, 0.20, 0.03) < 5.0 and _t("C", 0.20, 0.03) < 5.0


def test_e2_y_e3_tardan_el_doble():
    """E2 y E3 retiran una pieza y entregan otra: 12 movimientos. Ni a 0,40 m/s bajan de 5 s.
    Es el riesgo principal del pit de 10 s (ver PLAN.md); se confirma midiendo el brazo real."""
    assert _t("A", 0.20, 0.03) == pytest.approx(2 * _t(None, 0.20, 0.03), rel=0.15)
    assert _t("A", 0.40, 0.03) > 5.0


def test_falla_controlada_si_no_alcanza():
    brazo = BrazoSimulado()
    g = Geometria(T_brazo_dock=(0.0, 0.60, 0.0))           # mesa mal puesta
    r = EstrategiaCambio(brazo, g, reloj=lambda: brazo.tiempo).cambiar(PoseDock(0, 0, 0), "B")
    assert not r.ok and "fuera de" in r.error


def test_pieza_desconocida():
    r = EstrategiaCambio(BrazoSimulado()).cambiar(PoseDock(0, 0, 0), "Z")
    assert not r.ok
