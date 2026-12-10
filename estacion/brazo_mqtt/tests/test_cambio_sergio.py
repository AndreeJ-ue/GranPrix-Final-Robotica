"""Secuencias del brazo por estación con un brazo y una cámara falsos (sin JetCobot)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cambio_sergio as cs  # noqa: E402


class BrazoFalso:
    def __init__(self):
        self.log = []

    def set_gripper_value(self, v, vel):
        self.log.append(("garra", v))


def notebook(ve_cubo=True, agarra=True):
    """Los globales que dejaría el notebook de Sergio."""
    mc, log = BrazoFalso(), []
    g = dict(mc=mc, cap=object(), GARRA_ABIERTA=100, GARRA_CERRADA=0, VEL_GARRA=100,
             POSE_INICIAL="INICIAL", ANGULOS_DEJAR="DEJAR", ANGULOS_ALMACEN="ALMACEN",
             ORIENTACION_GARRA=[-178.0, 0.0, 0.0], Z_APROXIMACION_EXTRA=60.0, TIMEOUT_BUSQUEDA_QR=0.1)
    g["ir_a_pose_monitoreo"] = lambda m: mc.log.append(("monitoreo",))
    g["ir_a_angulos"] = lambda m, a: mc.log.append(("angulos", a))
    g["mover_coords"] = lambda m, c, modo=1: mc.log.append(("coords", tuple(c)))
    g["buscar_qr_estable"] = lambda cap, t: ("7", "esquinas") if ve_cubo else None
    g["localizar_cubo"] = lambda e: {"p_base": None}
    g["objetivo_garra"] = lambda loc: (200.0, 10.0, 60.0, 0.0)

    def recoger(m, obj):
        g["COORDENADAS_RECOGIDA"] = [200.0, 10.0, 60.0, -178.0, 0.0, 0.0]
        mc.log.append(("recoger", obj))
        return agarra
    g["recoger_cubo"] = recoger
    return g, mc


@pytest.fixture(autouse=True)
def en_tmp(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def pasos(mc):
    return [p[0] if p[0] != "angulos" else p[1] for p in mc.log]


def test_e1_deja_en_la_cuna_registrada():
    g, mc = notebook()
    cs.registrar_cuna(g, n=1)
    assert json.load(open("cuna_estacion1.json"))["x"] == 200.0
    mc.log.clear()
    cs.crear_cambio(g, 1)(None, (0, 0, 0))
    p = pasos(mc)
    assert p.index("ALMACEN") < p.index("coords") and "recoger" not in p and p[-1] == "monitoreo"


def test_e1_sin_cuna_registrada_es_error():
    g, _ = notebook()
    with pytest.raises(cs.ErrorBrazo, match="registrar_cuna"):
        cs.crear_cambio(g, 1)(None, (0, 0, 0))


@pytest.mark.parametrize("pieza", ["A", "B"])
def test_e2_e3_sacan_y_ponen(pieza):
    g, mc = notebook()
    cs.crear_cambio(g, 2)(pieza, (0, 0, 0))
    p = pasos(mc)
    assert p.index("recoger") < p.index("DEJAR") < p.index("ALMACEN") < len(p) - 1
    assert ("coords", (200.0, 10.0, 60.0, -178.0, 0.0, 0.0)) in mc.log     # vuelve a la cuna


def test_e4_solo_retira():
    g, mc = notebook()
    cs.crear_cambio(g, 4)("C", (0, 0, 0))
    p = pasos(mc)
    assert "recoger" in p and "DEJAR" in p and "ALMACEN" not in p


def test_sin_cubo_visible_o_garra_vacia_es_error():
    g, _ = notebook(ve_cubo=False)
    with pytest.raises(cs.ErrorBrazo, match="no ve"):
        cs.crear_cambio(g, 2)("A", (0, 0, 0))
    g, _ = notebook(agarra=False)
    with pytest.raises(cs.ErrorBrazo, match="vacía"):
        cs.crear_cambio(g, 4)("C", (0, 0, 0))


def test_faltan_celdas_de_sergio():
    with pytest.raises(cs.ErrorBrazo, match="faltan"):
        cs.crear_cambio({"mc": BrazoFalso()}, 1)
