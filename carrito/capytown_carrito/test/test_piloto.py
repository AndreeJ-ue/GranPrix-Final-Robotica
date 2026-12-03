"""El piloto completo contra el mundo simulado (core/mundo.py), con las reglas de vuelta de Race Control."""
import math

import pytest

from capytown_carrito.core.fsm import Estado
from capytown_carrito.core.logica_piloto import LogicaPiloto, Parametros
from capytown_carrito.core.mundo import Mundo, simular


@pytest.mark.parametrize("semilla", [1, 2, 3, 4, 5])
def test_tanda_completa_sin_intervenciones(semilla):
    L, M = LogicaPiloto(), Mundo(semilla=semilla)
    r = simular(L, M)
    assert r["estado"] == "FIN", L.motivo_falla
    assert r["validas"] == [True] * 4                       # Race Control da las 4 por válidas
    assert not [e for e in r["eventos"] if e["tipo"] == "intervencion"]
    assert len(L.pits) == 16
    assert max(p.t_pit for p in L.pits) < 10.0              # del frenado a la salida, con intercambio de 5 s
    assert max(p.e_pos_despues for p in L.pits) < 0.024     # todas las solicitudes dentro del margen
    assert r["t"] < 12 * 60


def test_recalibracion_converge_con_escalas_malas():
    """+3 % de distancia y -4 % de giro: peor que los valores por defecto del simulador del reto."""
    L, M = LogicaPiloto(), Mundo(sd=1.03, sa=0.96, semilla=7)
    r = simular(L, M)
    assert r["estado"] == "FIN", L.motivo_falla
    assert L.cal.cd == pytest.approx(1.03, abs=0.01)
    assert L.cal.ca == pytest.approx(0.96, abs=0.012)
    antes = [p.e_pos_antes for p in L.pits]
    assert sum(antes[12:]) / 4 < 0.5 * sum(antes[1:5]) / 4   # la última vuelta llega mucho mejor que la primera


def test_estacion_que_rechaza_no_es_intervencion():
    L, M = LogicaPiloto(), Mundo(semilla=3)
    rechazada = {"listo": False}

    def rechazar_una(mundo, logica):
        if not rechazada["listo"] and logica.estado is Estado.ESPERANDO and logica.dock == 2:
            mundo.solicitud = lambda msg: (mundo._pendientes.append(
                (mundo.t + 0.2, msg["dock"], {"v": 1, "ts": mundo.t + 0.2, "equipo": msg["equipo"], "ok": False})),
                setattr(mundo, "solicitud", Mundo.solicitud.__get__(mundo)))
            rechazada["listo"] = True

    r = simular(L, M, tras_iniciar=rechazar_una)
    assert r["estado"] == "FIN", L.motivo_falla
    assert r["validas"] == [True] * 4
    assert any(e["tipo"] == "reintento" for e in r["eventos"])


def test_bandera_roja_detiene_y_reanuda():
    L, M = LogicaPiloto(), Mundo(semilla=2)
    quieto = []

    def roja_10_s(mundo, logica):
        logica.bandera("roja" if 40 <= mundo.t < 50 else "verde")
        if 41 <= mundo.t < 50:
            quieto.append(mundo.pose)

    r = simular(L, M, tras_iniciar=roja_10_s)
    assert r["estado"] == "FIN", L.motivo_falla
    assert max(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(quieto, quieto[1:])) < 1e-9
    assert r["validas"] == [True] * 4


def test_sin_tag_falla_y_el_reset_humano_recupera():
    L, M = LogicaPiloto(), Mundo(semilla=4)
    leer = M.leer_tag
    M.leer_tag = lambda: None if L.dock == 3 and L.vuelta == 1 else leer()
    r = simular(L, M)
    assert r["estado"] == "FALLA" and "tag" in L.motivo_falla
    M.leer_tag = leer
    L.orden("reset_carrito", M.t)           # un humano lo revisa: intervención (la cuenta el puente)
    r = simular(L, M, t_max=12 * 60)
    assert r["estado"] == "FIN", L.motivo_falla


# ------------------------------------------------------------ retención de rumbo con IMU

def _una_vuelta(k, **mundo):
    L = LogicaPiloto(Parametros(vueltas=1, k_rumbo=k))
    r = simular(L, Mundo(semilla=4, **mundo))
    return L, r


def test_imu_corrige_la_deriva_en_la_recta():
    """Un lado empuja más (0,01 rad/s al avanzar: ~11° en una recta de 2 m). Con la IMU la
    llegada queda mucho más cerca de la cruz."""
    sin_L, sin = _una_vuelta(0.0, deriva_recta=0.01)
    L, con = _una_vuelta(2.0, deriva_recta=0.01)
    peor_sin = max(p.e_pos_antes for p in sin_L.pits if p.e_pos_antes is not None)
    peor_con = max(p.e_pos_antes for p in L.pits if p.e_pos_antes is not None)
    assert con["estado"] == "FIN" and con["validas"] == [True]
    assert peor_con < 0.5 * peor_sin, (peor_con, peor_sin)
    assert L.imu_valida and abs(L.sesgo - 0.004) < 0.002       # estimó el sesgo del giróscopo quieto


def test_imu_invertida_se_apaga_sola():
    L, r = _una_vuelta(2.0, escala_gyro=-2.0)                   # mide el giro al revés
    assert not L.imu_valida and "giro IMU" in L.resumen()["imu"]
    assert r["estado"] == "FIN" and r["validas"] == [True]
