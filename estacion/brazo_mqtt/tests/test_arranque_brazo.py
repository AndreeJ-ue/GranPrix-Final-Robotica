"""Arranque del brazo en una celda: qué pasa cuando el brazo falla (sin JetCobot)."""
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import arranque_brazo as ab  # noqa: E402
from cambio_sergio import ErrorBrazo  # noqa: E402


class MC:
    def __init__(self):
        self.log = []

    def __getattr__(self, nombre):
        def f(*a, **k):
            self.log.append((nombre, a))
            return {"get_angles": [1.04, 2, 3, 4, 5, 6], "get_coords": [200, 10, 70, -178, 0, 0]}.get(nombre)
        return f


def modulo(recoge=True, ve=True):
    S = SimpleNamespace(GARRA_ABIERTA=100, GARRA_CERRADA=0, VEL_GARRA=1, POSE_INICIAL=[0] * 6, ANGULOS_DEJAR=[1] * 6,
                        ANGULOS_ALMACEN=[2] * 6, ORIENTACION_GARRA=[-178, 0, 0], Z_APROXIMACION_EXTRA=60,
                        COORDENADAS_RECOGIDA=[200, 10, 60, -178, 0, 0])
    S.ir_a_pose_monitoreo = lambda mc: mc.send_angles("monitoreo")
    S.ir_a_angulos = lambda mc, a: mc.send_angles(a)
    S.mover_coords = lambda mc, c, modo=1: mc.send_coords(c)
    S.recoger_cubo = lambda mc, o: (mc.send_coords(o), recoge)[1]
    S.buscar_qr_estable = lambda cap, t: ("1", "e") if ve else None
    S.localizar_cubo = lambda e: {"p_base": 1}
    S.objetivo_garra = lambda loc: (200.0, 0.0, 60.0, 0.0)
    return S


@pytest.fixture(autouse=True)
def rapido(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("cambio_sergio.time.sleep", lambda s: None)


def puesto(n=2, t_mano=5.0, **k):
    return ab.Puesto(n, modulo(**k), MC(), object(), t_mano=t_mano, log=lambda *_: None)


def confirmar_cuando_espere(p):
    def f():
        while p.esperando is None:
            threading.Event().wait(0.01)
        p.confirmar()
    threading.Thread(target=f, daemon=True).start()


def test_si_el_brazo_puede_no_pide_ayuda():
    p = puesto()
    p.cambio("A", (0, 0, 0))
    assert p.a_mano == 0


def test_si_el_brazo_falla_espera_a_la_persona_y_lo_cuenta():
    p = puesto(recoge=False)
    confirmar_cuando_espere(p)
    p.cambio("A", (0, 0, 0))
    assert p.a_mano == 1


def test_si_nadie_confirma_la_estacion_no_dice_que_hizo_el_cambio():
    p = puesto(recoge=False, t_mano=0.05)
    with pytest.raises(ErrorBrazo):
        p.cambio("A", (0, 0, 0))


def test_sin_brazo_todo_es_a_mano():
    p = ab.Puesto(1, log=lambda *_: None)
    confirmar_cuando_espere(p)
    p.cambio(None, (0, 0, 0))
    assert p.a_mano == 1


def test_parar_corta_la_secuencia_y_no_manda_mas_movimientos():
    p = puesto()
    mc = p.mc_real
    p.S.recoger_cubo = lambda m, o: (p.parar(), True)[1]
    confirmar_cuando_espere(p)
    p.cambio("A", (0, 0, 0))
    despues = mc.log[[x[0] for x in mc.log].index("stop") + 1:]
    assert not [x for x in despues if x[0].startswith("send")] and p.a_mano == 1


def test_posiciones_ensenadas_se_guardan_y_se_usan():
    p = puesto(n=1, ve=False)
    p.guardar_pose("ANGULOS_ALMACEN")
    p.guardar_cuna()
    assert json.load(open("poses_estacion1.json")) == {"ANGULOS_ALMACEN": [1.0, 2, 3, 4, 5, 6]}
    q = ab.Puesto(1, modulo(ve=False), MC(), None, log=lambda *_: None)
    assert q.S.ANGULOS_ALMACEN == [1.0, 2, 3, 4, 5, 6]
    q.cambio(None, (0, 0, 0))                # sin cámara: usa la cuna enseñada
    assert q.a_mano == 0 and ("send_coords", ([200, 10, 70, -178, 0, 0],)) in q.mc_real.log


def test_en_e2_sin_ver_el_cubo_usa_la_cuna_ensenada():
    p = puesto(n=2, ve=False)
    p.guardar_cuna()
    p.cambio("A", (0, 0, 0))
    assert p.a_mano == 0
