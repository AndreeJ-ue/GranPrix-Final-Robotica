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


@pytest.mark.parametrize("motivo, reintento", [(None, False), ("pose fuera de tolerancia", True)])
def test_estacion_que_rechaza_no_es_intervencion(motivo, reintento):
    """Un rechazo sin motivo y sin nuestro CAMBIANDO es 'no admitida' (turno de otro): espera en la
    cruz sin gastar reintentos. Si el motivo es la pose, es un reintento. Ninguno es intervención."""
    L, M = LogicaPiloto(), Mundo(semilla=3)
    rechazada = {"listo": False}
    extra = {"motivo": motivo} if motivo else {}

    def rechazar_una(mundo, logica):
        if not rechazada["listo"] and logica.estado is Estado.ESPERANDO and logica.dock == 2:
            mundo.solicitud = lambda msg: (mundo._pendientes.append(
                (mundo.t + 0.2, msg["dock"], {"v": 1, "ts": mundo.t + 0.2, "equipo": msg["equipo"], "ok": False, **extra})),
                setattr(mundo, "solicitud", Mundo.solicitud.__get__(mundo)))
            rechazada["listo"] = True

    r = simular(L, M, tras_iniciar=rechazar_una)
    assert r["estado"] == "FIN", L.motivo_falla
    assert r["validas"] == [True] * 4
    assert any(e["tipo"] == "reintento" for e in r["eventos"]) == reintento
    assert not [e for e in r["eventos"] if e["tipo"] == "intervencion"]
    assert any(x[1] is Estado.EN_COLA for x in L.fsm.historial) != reintento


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


# ------------------------------------------------------------ lecturas viejas del tag (memoria de Simón, V2.4)

def test_odometria_del_instante_de_la_foto():
    L = LogicaPiloto()
    for k in range(10):                                       # 0,1 m/s en x, odometría a 50 Hz
        L.odom((0.002 * k, 0.0, 0.0), 0.02 * k)
    assert L._odom_en(0.05)[0] == pytest.approx(0.005)        # interpolada entre muestras
    assert L._odom_en(0.30) is None                           # 120 ms después de la última: sin odometría


def test_lectura_vieja_se_descarta():
    L = LogicaPiloto()
    L.odom((0.0, 0.0, 0.0), 10.0)
    L.tag(9.5, 1, (0.0, 0.0, 0.0), ahora=10.0)                # 0,5 s de edad
    assert not L.lecturas and L.tags_descartados["vieja"] == 1
    L.tag(9.95, 1, (0.0, 0.0, 0.0), ahora=10.0)
    assert len(L.lecturas) == 1


def test_tanda_completa_con_latencia_de_camara():
    """150 ms desde la foto hasta el piloto (más que la Pi5 a 1280x720): con la odometría del
    instante de la foto, el acople sigue entrando en tolerancia."""
    L, M = LogicaPiloto(), Mundo(semilla=1, latencia_tag=0.15)
    r = simular(L, M)
    assert r["estado"] == "FIN", L.motivo_falla
    assert r["validas"] == [True] * 4
    assert max(p.e_pos_despues for p in L.pits) < 0.024
    assert L.tags_descartados == {"vieja": 0, "sin_odom": 0}
    assert sum(p.reintentos for p in L.pits) == 0             # con la odometría de llegada: 42 en 8 tandas


def test_latencia_excesiva_no_usa_lecturas_viejas():
    L, M = LogicaPiloto(), Mundo(semilla=1, latencia_tag=0.5)
    r = simular(L, M, t_max=60)
    assert r["estado"] == "FALLA" and "tag" in L.motivo_falla   # prefiere parar a acoplar con fotos viejas
    assert L.tags_descartados["vieja"] > 0 and not L.pits


# ------------------------------------------------------------ permiso de Race Control por tanda

def _listo(tanda_estado="T2", tanda_turno="T2", autorizado=True):
    L = LogicaPiloto()
    L.odom((0.0, 0.0, 0.0), 0.0)
    L.carrera({"tanda": tanda_estado, "fase": "carrera", "equipos": [5]})
    L.turno({"autorizado": autorizado, "tanda": tanda_turno})
    L.orden("iniciar", 0.0)
    L.paso(0.1)
    return L


def test_turno_retenido_de_otra_tanda_no_arranca():
    assert _listo(tanda_turno="T1").estado is Estado.ESPERA
    assert _listo().estado is Estado.ACOPLANDO


def test_sin_permiso_se_detiene_y_sigue_en_la_misma_tanda():
    L, M = LogicaPiloto(), Mundo(semilla=2)
    quieto = []

    def revocar_10_s(mundo, logica):
        logica.turno({"autorizado": not 40 <= mundo.t < 50, "tanda": "SIM"})
        if 41 <= mundo.t < 50:
            quieto.append(mundo.pose)

    r = simular(L, M, tras_iniciar=revocar_10_s)
    assert r["estado"] == "FIN", L.motivo_falla
    assert max(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(quieto, quieto[1:])) < 1e-9
    assert r["validas"] == [True] * 4


def test_otra_tanda_en_curso_es_falla():
    L, M = LogicaPiloto(), Mundo(semilla=2)

    def nueva_tanda(mundo, logica):
        if mundo.t >= 30:
            logica.carrera({"tanda": "OTRA", "fase": "carrera", "equipos": [5]})

    r = simular(L, M, tras_iniciar=nueva_tanda)
    assert r["estado"] == "FALLA" and "otra tanda" in L.motivo_falla


# ------------------------------------------------------------ 5 equipos: estaciones compartidas

@pytest.mark.parametrize("semilla", [1, 2, 3])
def test_otros_equipos_con_turno_de_estacion(semilla):
    """Otros carritos llegan a las cruces (2 por estación y minuto). Si el carrito pudiera leer el
    turno de la estación, espera antes de la cruz y nunca entra a una ocupada."""
    L, M = LogicaPiloto(), Mundo(semilla=semilla, otros=2.0, publicar_turno=True)
    r = simular(L, M)
    assert r["estado"] == "FIN", L.motivo_falla
    assert r["validas"] == [True] * 4
    assert M.ocupaciones > 10 and M.choques == 0
    assert any(x[1] is Estado.EN_COLA for x in L.fsm.historial)
    assert sum(p.reintentos for p in L.pits) == 0            # esperar no gasta reintentos


@pytest.mark.parametrize("semilla", [1, 2, 3])
def test_otros_equipos_solo_con_estado(semilla):
    """Sin el turno (ACL actual): CAMBIANDO o LISTA de otro bastan para esperar. Con la fase de
    acople del otro en 0 s (lo único que el estado no muestra), no hay choques."""
    L, M = LogicaPiloto(), Mundo(semilla=semilla, otros=2.0, fases_otro=(0.0, 6.0, 2.0))
    r = simular(L, M)
    assert r["estado"] == "FIN", L.motivo_falla
    assert r["validas"] == [True] * 4
    assert M.ocupaciones > 10 and M.choques == 0


def test_cambiando_de_otro_equipo_no_es_nuestro():
    L = LogicaPiloto()
    L.odom((0.0, 0.0, 0.0), 0.0)
    L.carrera({"tanda": "T", "fase": "carrera", "equipos": [5]})
    L.turno({"autorizado": True, "tanda": "T"})
    L.tanda_activa = "T"
    L.estacion_estado(1, {"estado": "CAMBIANDO"})            # atiende a otro desde antes
    L.fsm.ir(Estado.ACOPLANDO, 0.0)
    L.fsm.ir(Estado.ESPERANDO, 0.0)
    L.solicitud_msg, L.t_solicitud = {"dock": 1}, 0.0
    L.paso(0.1)
    assert L.estado is Estado.ESPERANDO                       # antes pasaba a INTERCAMBIO
    L.estacion_turno(1, {"equipo": 3})
    L.estacion_estado(1, {"estado": "LISTA"})
    L.estacion_estado(1, {"estado": "CAMBIANDO"})            # cambia, pero el turno es del 3
    assert not L.vio_cambiando
    L.estacion_turno(1, {"equipo": 5})
    L.estacion_estado(1, {"estado": "LISTA"})
    L.estacion_estado(1, {"estado": "CAMBIANDO"})
    assert L.vio_cambiando


# ------------------------------------------------------------ tablero: reiniciar vuelta

def test_reiniciar_vuelta_descarta_la_vuelta_en_curso_y_la_repite():
    L, M = LogicaPiloto(), Mundo(semilla=2)
    hecho = {"t": None}

    def reiniciar_en_e3(mundo, logica):
        if hecho["t"] is None and logica.vuelta == 2 and logica.dock == 3:
            logica.orden("reiniciar_vuelta", mundo.t)
            hecho["t"] = mundo.t

    r = simular(L, M, tras_iniciar=reiniciar_en_e3)
    assert hecho["t"] is not None
    assert r["estado"] == "FIN", L.motivo_falla
    assert [v["numero"] for v in r["vueltas"]] == [1, 2, 3, 4]   # la vuelta 2 se publica una sola vez
    assert r["validas"] == [True] * 4
    assert r["vueltas"][1]["t_inicio"] > hecho["t"]              # la vuelta 2 válida empezó después del reinicio
    assert L.resumen()["vueltas_meta"] == 4


# ------------------------------------------------------------ giro cerrado con /odom (7 dic)

@pytest.mark.parametrize("semilla", [1, 2, 3])
def test_giro_con_odometria_con_el_carrito_real(semilla):
    """Carrito como el del lab: gira 0,82 de lo comandado, con ruido de giro y zona muerta de
    0,2 rad/s en el sitio. Por tiempo (ca 1,0) no llega a ningún tag; cerrando con /odom, sí."""
    def mundo():
        return Mundo(sa=0.82, zona_muerta_w=0.2, ruido_w=0.03, semilla=semilla)
    r = simular(LogicaPiloto(Parametros(giro_odom=True, k_rumbo=2.0)), mundo())
    assert r["estado"] == "FIN" and r["validas"] == [True] * 4
    r = simular(LogicaPiloto(), mundo())
    assert r["estado"] == "FALLA"


def test_saltos_de_odometria_se_descartan():
    """En el carrito /odom saltó metros y decenas de grados de golpe. El piloto los descarta."""
    def mundo():
        return Mundo(sa=0.82, zona_muerta_w=0.2, saltos_odom=0.05, semilla=4)
    L = LogicaPiloto(Parametros(giro_odom=True, k_rumbo=2.0))
    r = simular(L, mundo())
    assert L.saltos_odom > 5
    assert r["estado"] == "FIN" and r["validas"] == [True] * 4


@pytest.mark.parametrize("semilla", [1, 2])
def test_tag_de_frente_con_rumbo_de_odometria(semilla):
    """La cámara real lee el tag siempre de frente: el giro que da no sirve. Con el rumbo de la
    visión el carrito falla; con el de /odom, corregido en cada tramo, da las 4 vueltas."""
    def mundo():
        return Mundo(sa=0.82, zona_muerta_w=0.2, ruido_w=0.03, tag_de_frente=True, semilla=semilla)
    r = simular(LogicaPiloto(Parametros(giro_odom=True, k_rumbo=2.0)), mundo())
    assert r["estado"] == "FALLA"
    L = LogicaPiloto(Parametros(giro_odom=True, k_rumbo=2.0, rumbo_vision=False))
    r = simular(L, mundo())
    assert r["estado"] == "FIN" and r["validas"] == [True] * 4
    assert len(L.correcciones_rumbo) >= 12


def test_sin_odometria_no_se_mueve_y_sigue_al_volver():
    """Corte de /odom de 4 s en plena recta (ESP32/micro-ROS): el carrito espera quieto y sigue."""
    L = LogicaPiloto(Parametros(giro_odom=True, k_rumbo=2.0, rumbo_vision=False))
    r = simular(L, Mundo(sa=0.82, zona_muerta_w=0.2, corte_odom=(15.0, 19.0), semilla=1))
    assert L.cortes_odom >= 1
    assert r["estado"] == "FIN" and r["validas"] == [True] * 4


def test_giro_con_odometria_congelada_es_falla_y_no_da_vueltas():
    """7 dic: /odom llegaba pero no cambiaba y el carrito giró 2,5 vueltas. Ahora para enseguida."""
    L = LogicaPiloto(Parametros(giro_odom=True, k_rumbo=2.0, rumbo_vision=False))
    M = Mundo(sa=0.82, zona_muerta_w=0.2, odom_congelada=(5.0, 1e9), semilla=1)
    r = simular(L, M)
    assert r["estado"] == "FALLA" and "giro sin respuesta" in L.motivo_falla
    assert r["t"] < 10.0


@pytest.mark.parametrize("semilla", [1, 2])
def test_acople_suave_con_retardo_del_carrito_real(semilla):
    """Con 0,3 s entre la orden y el movimiento, el acople de antes oscila y falla; el suave no."""
    def mundo():
        return Mundo(sa=0.82, zona_muerta_w=0.2, ruido_w=0.03, tag_de_frente=True, retardo_cmd=0.3,
                     semilla=semilla)
    base = dict(giro_odom=True, k_rumbo=2.0, rumbo_vision=False)
    assert simular(LogicaPiloto(Parametros(**base)), mundo())["estado"] == "FALLA"
    r = simular(LogicaPiloto(Parametros(**base, acople_suave=True)), mundo())
    assert r["estado"] == "FIN" and r["validas"] == [True] * 4
