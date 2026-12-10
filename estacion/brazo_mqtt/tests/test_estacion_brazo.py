"""Reglas de la estación del brazo, sin broker ni brazo:  python -m pytest estacion/brazo_mqtt/tests"""
import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import estacion_brazo as eb  # noqa: E402


def solicitud(dock=1, dx=0.01, dy=-0.01, dth=2.0, pieza=None, equipo=5):
    return {"v": 1, "ts": 0, "equipo": equipo, "dock": dock, "pose": {"dx": dx, "dy": dy, "dth": dth},
            "pieza_trae": pieza}


def test_acepta_dentro_de_tolerancia():
    ok, motivo, d = eb.LogicaEstacion(1).revisar(solicitud())
    assert ok and d["pose"] == (0.01, -0.01, 2.0)


@pytest.mark.parametrize("s,texto", [
    (solicitud(dx=0.05), "tolerancia"), (solicitud(dth=7.0), "tolerancia"), (solicitud(dock=2), "dock"),
    (solicitud(equipo=3), "equipo"), ({"equipo": 5}, "mal formada"), (solicitud(pieza="Z"), "pieza"),
])
def test_rechazos(s, texto):
    ok, motivo, _ = eb.LogicaEstacion(1, equipos=[5]).revisar(s)
    assert not ok and texto in motivo


def test_no_acepta_dos_a_la_vez():
    L = eb.LogicaEstacion(1)
    L.estado = "CAMBIANDO"
    assert not L.revisar(solicitud())[0]


def test_secuencia_de_piezas_del_reto():
    assert [eb.DEJA[p] for p in (None, "A", "B", "C")] == ["A", "B", "C", None]


class ClienteFalso:
    """Lo mínimo de paho que usa Estacion: guarda lo publicado."""

    def __init__(self):
        self.publicado = []

    def will_set(self, *a, **k):
        pass

    def publish(self, topico, payload, qos=0, retain=False):
        self.publicado.append((topico, json.loads(payload), retain))

    def subscribe(self, *a, **k):
        pass


def estacion(monkeypatch, **kw):
    monkeypatch.setattr(eb, "_cliente", lambda *a, **k: ClienteFalso())
    e = eb.Estacion(n=2, broker="x", log=lambda *a: None, **kw)
    e._conectado(e.cl)
    return e


class Mensaje:
    def __init__(self, d):
        self.payload = json.dumps(d).encode()


def esperar(cond, t=2.0):
    fin = time.time() + t
    while time.time() < fin and not cond():
        time.sleep(0.01)
    return cond()


def resultados(e):
    return [m for t, m, _ in e.cl.publicado if t.endswith("/resultado")]


def test_cambio_completo_publica_cambiando_y_resultado(monkeypatch):
    llamado = []
    e = estacion(monkeypatch, cambio=lambda pieza, pose: llamado.append((pieza, pose)))
    e._mensaje(None, None, Mensaje(solicitud(dock=2, pieza="A")))
    assert esperar(lambda: resultados(e))
    r = resultados(e)[0]
    assert r["ok"] and r["equipo"] == 5 and r["pieza_dejo"] == "B"
    assert llamado == [("A", (0.01, -0.01, 2.0))]
    estados = [m["estado"] for t, m, ret in e.cl.publicado if t.endswith("/estado")]
    assert "CAMBIANDO" in estados and estados[-1] == "LIBRE"
    assert all(ret for t, _, ret in e.cl.publicado if t.endswith("/estado"))     # retenido


def test_error_del_brazo_es_resultado_falso(monkeypatch):
    def falla(pieza, pose):
        raise RuntimeError("no encontró el cubo")
    e = estacion(monkeypatch, cambio=falla)
    e._mensaje(None, None, Mensaje(solicitud(dock=2, pieza="A")))
    assert esperar(lambda: resultados(e))
    assert resultados(e)[0]["ok"] is False and e.L.estado == "LIBRE"


def test_pose_mala_no_mueve_el_brazo(monkeypatch):
    llamado = []
    e = estacion(monkeypatch, cambio=lambda *a: llamado.append(a))
    e._mensaje(None, None, Mensaje(solicitud(dock=2, dx=0.08)))
    assert resultados(e)[0]["ok"] is False and not llamado


def test_simulado_no_necesita_brazo(monkeypatch):
    e = estacion(monkeypatch, simular=0.05)
    e._mensaje(None, None, Mensaje(solicitud(dock=2, pieza="B")))
    assert esperar(lambda: resultados(e))
    assert resultados(e)[0]["pieza_dejo"] == "C"


def test_compatible_con_el_piloto():
    """El resultado que publica la estación lo entiende el piloto (contrato del carrito)."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "carrito" / "capytown_carrito"))
    from capytown_carrito.core import contrato
    r = eb.LogicaEstacion(1).resultado(5, True, "A", 4.2)
    assert contrato.resultado_es_nuestro(contrato.leer(json.dumps(r)), 5)
    s = contrato.solicitud(5, 1, 0.01, 0.0, 0.03)
    assert eb.LogicaEstacion(1).revisar(json.loads(contrato.a_json(s)))[0]


def test_reloj_atrasado_del_brazo_se_corrige_con_la_hora_de_la_laptop():
    """10 dic: el brazo 1 iba 2 h 10 min atrasado y Race Control no habría contado sus pits."""
    import json
    import time
    from types import SimpleNamespace

    from estacion_brazo import T_HORA, Estacion
    est = Estacion(n=1, broker="x", simular=1.0, log=lambda *_: None)
    est._mensaje(None, None, SimpleNamespace(topic=T_HORA, payload=json.dumps({"ts": time.time() + 7773})))
    assert abs(est.L.resultado(5, True, "A", 1.0)["ts"] - (time.time() + 7773)) < 1.0
    assert abs(est.L.mensaje_estado()["ts"] - (time.time() + 7773)) < 1.0
    est._mensaje(None, None, SimpleNamespace(topic=T_HORA, payload=b"basura"))       # no rompe
