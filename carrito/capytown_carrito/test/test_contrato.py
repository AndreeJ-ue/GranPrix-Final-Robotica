"""Nuestros mensajes contra los modelos pydantic del curso (pc-race/contrato/modelos.py).

Necesita el repo del curso y Python 3.11+ con pydantic 2: corre en la laptop, no en el Pi5.
Busca el repo en $GRANPRIX_REPO, en vendor/granprix o en ../../ExFinal/GranPrix; si no lo
encuentra, se salta.
"""
import math
import os
import sys
from pathlib import Path

import pytest

from capytown_carrito.core import contrato as c

RAIZ = Path(__file__).resolve().parents[3]      # capytown_eq05_final/
CANDIDATOS = [os.environ.get("GRANPRIX_REPO"), RAIZ / "vendor" / "granprix", RAIZ.parents[1] / "ExFinal" / "GranPrix"]


def _modelos():
    if sys.version_info < (3, 11):
        pytest.skip("el contrato del curso necesita Python 3.11+")
    pytest.importorskip("pydantic")
    for cand in CANDIDATOS:
        if cand and (Path(cand) / "pc-race" / "contrato" / "modelos.py").exists():
            sys.path.insert(0, str(Path(cand) / "pc-race"))
            from contrato import modelos, topicos   # noqa: E402
            return modelos, topicos
    pytest.skip("no encuentro el repo del curso")


@pytest.fixture(scope="module")
def curso():
    return _modelos()


def test_solicitud_valida_y_en_grados(curso):
    modelos, _ = curso
    msg = c.solicitud(5, 2, 0.021, -0.012, math.radians(1.8), ts=1764001234.12)
    m = modelos.SolicitudMsg.model_validate_json(c.a_json(msg))
    assert (m.equipo, m.dock, m.pieza_trae) == (5, 2, "A")
    assert m.pose.dth == pytest.approx(1.8)


@pytest.mark.parametrize("dock,pieza", [(1, None), (2, "A"), (3, "B"), (4, "C")])
def test_pieza_que_trae(curso, dock, pieza):
    modelos, _ = curso
    m = modelos.SolicitudMsg.model_validate_json(c.a_json(c.solicitud(5, dock, 0, 0, 0)))
    assert m.pieza_trae == pieza


def test_telemetria_evento_vuelta(curso):
    modelos, _ = curso
    modelos.TelemetriaMsg.model_validate_json(c.a_json(
        c.telemetria(5, 1.0, 0.4, 0.1, bateria=7.9, velocidad=0.1, vuelta=2, cd=1.01)))
    modelos.TelemetriaMsg.model_validate_json(c.a_json(c.telemetria(5)))
    ev = modelos.EventoMsg.model_validate_json(c.a_json(c.intervencion(5, "web")))
    assert ev.tipo == "intervencion" and ev.subtipo == "web"
    modelos.EventoMsg.model_validate_json(c.a_json(c.evento_pit(5, 3, "reintento")))
    v = modelos.VueltaMsg.model_validate_json(c.a_json(c.vuelta(5, 1, 100.0, 220.0)))
    assert v.estaciones == [1, 2, 3, 4]


def test_topicos_coinciden(curso):
    _, topicos = curso
    assert c.t_estado_carrera() == topicos.topico_estado_carrera()
    assert c.t_bandera() == topicos.topico_bandera()
    assert c.t_turno(5) == topicos.topico_turno_carrito(5)
    for canal in ("telemetria", "evento", "vuelta"):
        r = topicos.interpretar(c.t_carrito(5, canal))
        assert (r.origen, r.numero, r.canal) == ("carrito", 5, canal)
    r = topicos.interpretar(c.t_estacion(3, "solicitud"))
    assert (r.origen, r.numero, r.canal) == ("estacion", 3, "solicitud")


def test_leemos_lo_que_publica_race_control(curso):
    modelos, _ = curso
    estado = modelos.EstadoCarreraMsg(ts=1.0, tanda="T1", fase="carrera", equipos=[3, 5]).model_dump_json()
    assert c.en_carrera(c.leer(estado), 5) and not c.en_carrera(c.leer(estado), 7)
    turno = modelos.TurnoCarritoMsg(ts=1.0, autorizado=True, tanda="T1").model_dump_json()
    assert c.autorizado(c.leer(turno))
    res = modelos.ResultadoMsg(ts=2.0, equipo=5, ok=True, pieza_dejo="B", t_cambio=5.1).model_dump_json()
    assert c.resultado_es_nuestro(c.leer(res), 5)


def test_intervencion_rechaza_subtipo_fuera_del_contrato():
    with pytest.raises(ValueError):
        c.intervencion(5, "otra")


def test_leer_descarta_basura_y_entiende_last_will():
    assert c.leer(b"no es json") is None
    assert c.leer('{"v": 2, "ts": 1}') is None
    assert c.leer(b"OFFLINE") == {"estado": "OFFLINE"}
