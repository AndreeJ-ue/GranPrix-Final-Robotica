"""Lógica del puente (core/puente.py) sin ROS ni broker.

Las pruebas marcadas con `curso` arman los mensajes de entrada con los modelos pydantic de Race
Control y validan los de salida con los mismos modelos e `interpretar` de sus tópicos: si el
contrato del curso cambia, fallan aquí y no en la pista. Se saltan si no está el repo del curso.
"""
import json
import math

import pytest

from capytown_carrito.core import contrato as c
from capytown_carrito.core.puente import LogicaPuente, t_conexion

from test_contrato import _modelos

EQ = 5


@pytest.fixture
def p():
    return LogicaPuente(EQ, ack_max=0.6)


@pytest.fixture(scope="module")
def curso():
    return _modelos()


# ------------------------------------------------------------------ enlace

def test_enlace_exige_puback_reciente(p):
    assert not p.enlace_ok(0.0)
    p.al_conectar(10.0)
    assert p.enlace_ok(10.5)
    assert not p.enlace_ok(10.7)              # el broker dejó de confirmar la sonda
    p.ack(10.7)
    assert p.enlace_ok(11.0)
    p.al_desconectar()
    assert not p.enlace_ok(11.0)


def test_will_y_conexion_en_topico_propio(p):
    topico, payload, qos, retenido = p.will()
    assert topico == t_conexion(EQ) == "granprix/eq05/conexion"
    assert json.loads(payload)["estado"] == "OFFLINE" and qos == 1 and retenido
    (t2, payload2, _, ret2), = p.al_conectar(1.0)
    assert t2 == topico and json.loads(payload2)["estado"] == "ONLINE" and ret2


def test_topicos_propios_no_los_lee_race_control(curso):
    """La sonda no debe meter ruido en las métricas de Race Control."""
    _, topicos = curso
    assert topicos.interpretar(t_conexion(EQ)) is None


# ------------------------------------------------------------------ broker -> ROS

def test_entrante_desde_los_modelos_de_race_control(p, curso):
    m, _ = curso
    estado = m.EstadoCarreraMsg(ts=1.0, tanda="T1", fase=m.FaseMsg.CARRERA, equipos=[3, 5], t_carrera=12.0)
    (ros, data), = p.entrante(c.t_estado_carrera(), estado.model_dump_json().encode())
    assert ros == "/granprix/estado" and c.en_carrera(json.loads(data), EQ)

    turno = m.TurnoCarritoMsg(ts=1.0, autorizado=True, tanda="T1")
    (ros, data), = p.entrante(c.t_turno(EQ), turno.model_dump_json().encode())
    assert ros == "/granprix/turno" and c.autorizado(json.loads(data))

    bandera = m.BanderaMsg(ts=2.0, bandera="roja")
    assert p.entrante(c.t_bandera(), bandera.model_dump_json().encode()) == [("/granprix/bandera", "roja")]

    est = m.EstadoEstacionMsg(ts=3.0, estado=m.EstadoEstacion.CAMBIANDO)
    (ros, data), = p.entrante("granprix/estacion/2/estado", est.model_dump_json().encode())
    assert ros == "/estacion/estado" and json.loads(data) == {"n": 2, "msg": json.loads(est.model_dump_json())}

    res = m.ResultadoMsg(ts=4.0, equipo=EQ, ok=True, pieza_dejo="B", t_cambio=5.8)
    (ros, data), = p.entrante("granprix/estacion/2/resultado", res.model_dump_json().encode())
    d = json.loads(data)
    assert ros == "/estacion/resultado" and d["n"] == 2 and c.resultado_es_nuestro(d["msg"], EQ)

    t = p.tablero(5.0)
    assert t["fase"] == "carrera" and t["en_tanda"] and t["autorizado"] and t["bandera"] == "roja"
    assert t["estaciones"] == {"2": "CAMBIANDO"} and p.invalidos == 0


def test_resultado_de_otro_equipo_no_llega_al_piloto(p):
    otro = c.a_json({"v": 1, "ts": 1.0, "equipo": 7, "ok": True})
    assert p.entrante("granprix/estacion/3/resultado", otro) == []
    assert p.invalidos == 0


def test_last_will_de_estacion_en_texto_plano(p):
    (ros, data), = p.entrante("granprix/estacion/4/estado", b"OFFLINE")
    assert json.loads(data)["msg"]["estado"] == "OFFLINE"


@pytest.mark.parametrize("topico,payload", [
    ("granprix/carrera/estado", b"{no es json"),
    ("granprix/carrera/estado", b'{"v": 1, "ts": 1}'),              # sin fase
    ("granprix/carrera/bandera", b'{"v": 1, "ts": 1, "bandera": "azul"}'),
    ("granprix/eq05/turno", b'{"v": 2, "ts": 1, "autorizado": true}'),   # versión desconocida
    ("granprix/estacion/1/estado", b'{"v": 1, "ts": 1, "estado": "DORMIDA"}'),
    ("granprix/estacion/1/resultado", b'{"v": 1, "ts": 1, "ok": true}'),  # sin equipo
])
def test_invalido_se_descarta_y_cuenta(p, topico, payload):
    assert p.entrante(topico, payload) == []
    assert p.invalidos == 1


# ------------------------------------------------------------------ ROS -> broker

def test_saliente_valida_en_race_control(p, curso):
    m, topicos = curso
    sol = c.solicitud(EQ, 3, 0.012, -0.008, math.radians(2.0), ts=10.0)
    (top, payload, qos, ret), = p.saliente("solicitud", json.dumps(sol))
    ruta = topicos.interpretar(top)
    assert (ruta.origen, ruta.numero, ruta.canal) == ("estacion", 3, "solicitud") and qos == 1 and not ret
    assert m.SolicitudMsg.model_validate_json(payload).pose.dth == pytest.approx(2.0)

    ev = c.evento_pit(EQ, 3, "pit_ok", ts=11.0)
    (top, payload, qos, _), = p.saliente("evento", json.dumps(ev))
    assert topicos.interpretar(top).canal == "evento" and qos == 1
    m.EventoMsg.model_validate_json(payload)

    vu = c.vuelta(EQ, 1, 100.0, 190.0, ts=190.0)
    (top, payload, _, _), = p.saliente("vuelta", json.dumps(vu))
    ruta = topicos.interpretar(top)
    assert (ruta.origen, ruta.numero, ruta.canal) == ("carrito", EQ, "vuelta")
    assert m.VueltaMsg.model_validate_json(payload).t_fin == 190.0


@pytest.mark.parametrize("canal,msg", [
    ("solicitud", {"v": 1, "ts": 1, "equipo": 7, "dock": 1, "pose": {"dx": 0, "dy": 0, "dth": 0}}),  # otro equipo
    ("solicitud", {"v": 1, "ts": 1, "equipo": EQ, "dock": 5, "pose": {"dx": 0, "dy": 0, "dth": 0}}),  # dock 5
    ("telemetria", {"v": 1, "ts": 1, "equipo": EQ}),                                                 # canal ajeno
])
def test_saliente_rechaza(p, canal, msg):
    assert p.saliente(canal, json.dumps(msg)) == []
    assert p.saliente("solicitud", "{roto") == []


def test_telemetria_valida_y_con_pose_del_piloto(p, curso):
    m, topicos = curso
    top, payload, qos, _ = p.telemetria(1.0)
    assert topicos.interpretar(top).canal == "telemetria" and qos == 0
    tel = m.TelemetriaMsg.model_validate_json(payload)
    assert tel.equipo == EQ and tel.pose is None and json.loads(payload)["piloto"] is False

    p.estado_piloto(json.dumps({"estado": "NAVEGANDO", "dock": 2, "vuelta": 1, "cd": 1.01, "ca": 0.99,
                                "reintentos": 0, "pose": [1.2, 0.4, math.pi / 2]}), 2.0)
    top, payload, _, _ = p.telemetria(2.5, velocidad=0.1)
    tel = m.TelemetriaMsg.model_validate_json(payload)
    assert tel.pose == {"x": 1.2, "y": 0.4, "th": 90.0} and tel.velocidad == 0.1
    assert json.loads(payload)["estado"] == "NAVEGANDO"
    _, payload, _, _ = p.telemetria(5.0)                    # el piloto calló 3 s: no se inventa pose
    assert json.loads(payload)["pose"] is None


# ------------------------------------------------------------------ tablero

def test_iniciar_no_es_intervencion(p):
    ros, mqtt = p.comando("iniciar", 1.0)
    assert ros == [("/granprix/orden", json.dumps({"cmd": "iniciar"}))] and mqtt == []
    assert p.intervenciones == []


@pytest.mark.parametrize("cmd", ["estop", "reanudar", "reset_carrito"])
def test_ordenes_del_tablero_son_intervencion_web(p, curso, cmd):
    m, _ = curso
    ros, mqtt = p.comando(cmd, 2.0)
    assert json.loads(ros[0][1]) == {"cmd": cmd}
    (top, payload, qos, _), = mqtt
    ev = m.EventoMsg.model_validate_json(payload)
    assert top == "granprix/eq05/evento" and ev.tipo == "intervencion" and ev.subtipo == "web" and ev.declarada


def test_declarar_usa_el_subtipo_elegido(p, curso):
    m, _ = curso
    ros, mqtt = p.comando("declarar", 3.0, "fisica")
    assert ros == []
    assert m.EventoMsg.model_validate_json(mqtt[0][1]).subtipo == "fisica"
    with pytest.raises(ValueError):
        p.comando("declarar", 3.0, "magia")
    with pytest.raises(ValueError):
        p.comando("acelerar", 3.0)
    assert len(p.intervenciones) == 1


def test_turno_de_estacion_solo_si_se_habilita():
    """El ACL actual no deja al carrito leer granprix/estacion/+/turno: por defecto ni se suscribe."""
    p = LogicaPuente(EQ)
    assert not any("turno" in t and "estacion" in t for t, _ in p.suscripciones())
    assert p.entrante("granprix/estacion/2/turno", b'{"v": 1, "ts": 1, "equipo": 3}') == []
    p = LogicaPuente(EQ, leer_turno_estacion=True)
    assert ("granprix/estacion/+/turno", 1) in p.suscripciones()
    (ros, data), = p.entrante("granprix/estacion/2/turno", b'{"v": 1, "ts": 1, "equipo": 3}')
    assert ros == "/estacion/turno" and json.loads(data) == {"n": 2, "msg": {"v": 1, "ts": 1, "equipo": 3}}
