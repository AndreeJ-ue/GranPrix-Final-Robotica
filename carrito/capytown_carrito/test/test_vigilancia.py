"""Reglas del vigilante (core/vigilancia.py) y su efecto en el piloto. Sin ROS."""
import math

import pytest

from capytown_carrito.core.fsm import Estado
from capytown_carrito.core.logica_piloto import LogicaPiloto, Parametros
from capytown_carrito.core.mundo import Mundo, simular
from capytown_carrito.core.vigilancia import Vigilancia


def listo(t=0.0):
    V = Vigilancia()
    V.latido(t, True)
    V.orden_piloto(t, 0.1, 0.2)
    return V


def test_pasa_la_orden_si_todo_esta_bien():
    assert listo().salida(0.1) == (0.1, 0.2, None)


def test_sin_broker_frena_a_los_1_5_s_aunque_nadie_avise():
    V = listo()
    V.orden_piloto(1.6, 0.1, 0.0)           # el piloto sigue mandando, el puente calló
    assert V.salida(1.4)[2] is None
    assert V.salida(1.6) == (0.0, 0.0, "sin_broker")


def test_enlace_false_frena_al_instante():
    V = listo()
    V.latido(0.05, False)
    assert V.salida(0.06)[2] == "sin_broker"


def test_estop_enclavado_no_se_libera_al_volver_el_broker():
    V = listo()
    V.comando("estop")
    V.latido(0.5, False)
    V.latido(1.0, True)                       # el broker volvió
    V.orden_piloto(1.0, 0.1, 0.0)
    assert V.salida(1.01)[2] == "estop"
    V.comando("reanudar")                     # solo una orden humana explícita lo libera
    assert V.salida(1.02)[2] is None


def test_bandera_roja_y_piloto_colgado():
    V = listo()
    V.bandera("roja")
    assert V.salida(0.1)[2] == "bandera_roja"
    V.bandera("verde")
    assert V.salida(0.5)[2] == "sin_orden"    # la última orden tiene más de 0,3 s


@pytest.mark.parametrize("v,w,esperado", [(0.5, 2.0, (0.20, 0.8)), (-0.5, -2.0, (-0.20, -0.8)),
                                          (math.nan, math.inf, (0.0, 0.0))])
def test_recorta_a_los_maximos_del_reto(v, w, esperado):
    V = listo()
    V.orden_piloto(0.0, v, w)
    assert V.salida(0.1)[:2] == esperado


def test_piloto_congela_el_tramo_mientras_el_vigilante_frena():
    """Si el vigilante frena en medio de una recta, el tramo (por tiempo) no debe darse por hecho."""
    pausado = {"hecho": False}

    def cortar_red(mundo, logica):
        if logica.estado is Estado.NAVEGANDO and mundo.t > 40 and not pausado["hecho"]:
            logica.vigilante("sin_broker")
            pausado.update(hecho=True, t=mundo.t)
        elif pausado["hecho"] and mundo.t > pausado["t"] + 5 and logica.detenido:
            logica.vigilante("ok")

    L = LogicaPiloto(Parametros(vueltas=1))
    r = simular(L, Mundo(semilla=3), tras_iniciar=cortar_red)
    assert pausado["hecho"]
    assert r["estado"] == "FIN" and r["validas"] == [True]
    base = LogicaPiloto(Parametros(vueltas=1))
    simular(base, Mundo(semilla=3))
    peor = lambda L: max(p.e_pos_antes for p in L.pits if p.e_pos_antes is not None)
    assert peor(L) < peor(base) + 0.02           # la pausa no le "comió" distancia al tramo


# ------------------------------------------------------------ modo mixto (decisión del 4 dic)

def test_tras_la_roja_sigue_solo_al_volver_la_verde():
    V = listo()
    V.bandera("roja")
    assert V.salida(0.1)[2] == "bandera_roja"
    V.bandera("verde")
    V.latido(0.2, True)
    V.orden_piloto(0.2, 0.1, 0.0)
    assert V.salida(0.25)[2] is None              # sin orden humana: no es intervención


def test_enlace_perdido_queda_enclavado_hasta_reanudar():
    V = listo()
    V.latido(0.5, False)                          # se cae el broker
    assert V.salida(0.6)[2] == "sin_broker"
    V.latido(1.0, True)                           # vuelve
    V.orden_piloto(1.0, 0.1, 0.0)
    assert V.salida(1.05) == (0.0, 0.0, "enlace_perdido")
    V.comando("reanudar")
    assert V.salida(1.1)[2] is None


def test_enlace_que_vence_por_silencio_tambien_se_enclava():
    V = listo()
    V.orden_piloto(2.0, 0.1, 0.0)
    assert V.salida(2.0)[2] == "sin_broker"      # el puente calló 2 s
    V.latido(2.1, True)
    assert V.salida(2.15)[2] == "enlace_perdido"


def test_reanudar_sin_broker_no_libera():
    V = listo()
    V.latido(0.5, False)
    V.comando("reanudar")
    V.orden_piloto(0.6, 0.1, 0.0)
    assert V.salida(0.6)[2] == "sin_broker"
    V.latido(0.7, True)
    assert V.salida(0.75)[2] == "enlace_perdido"  # se volvió a enclavar: hay que reanudar con el broker


def test_al_arrancar_no_hay_nada_que_enclavar():
    V = Vigilancia()
    V.orden_piloto(0.0, 0.1, 0.0)
    assert V.salida(0.0)[2] == "sin_broker"
    V.latido(0.1, True)
    V.orden_piloto(0.1, 0.1, 0.0)
    assert V.salida(0.15)[2] is None
