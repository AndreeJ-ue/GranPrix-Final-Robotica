"""Pruebas de la lógica pura del carrito. Corren sin ROS:  python -m pytest carrito/capytown_carrito/test"""
import math
import random

import pytest

from capytown_carrito.core import geometria as geo
from capytown_carrito.core.acople import Acople
from capytown_carrito.core.calibracion import Calibrador
from capytown_carrito.core.fsm import Estado, Maquina, TransicionInvalida
from capytown_carrito.core.planificador import perfil, planear


@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_tramo_nominal_es_giro_90_y_2m(n):
    tr = planear(geo.pose_dock(n), geo.SIGUIENTE[n])
    assert tr.phi == pytest.approx(math.pi / 2)
    assert tr.L == pytest.approx(geo.LADO)
    assert tr.t_previsto == pytest.approx(math.pi / 2 / 0.5 + 20.0)


def test_ejecutor_divide_por_escalas():
    tr = planear(geo.pose_dock(1), 2, cd=1.02, ca=0.97)
    assert tr.L_cmd == pytest.approx(2.0 / 1.02)
    assert tr.phi_cmd == pytest.approx((math.pi / 2) / 0.97)
    assert perfil(0.1, tr) == (0.0, 0.5)
    assert perfil(tr.t_giro + 1, tr) == (0.10, 0.0)
    assert perfil(tr.t_previsto + 0.1, tr) == (0.0, 0.0)


def test_componer_y_relativa_son_inversas():
    base, p = (0.3, -0.2, 0.7), (1.1, 0.5, -2.0)
    assert geo.componer(base, geo.relativa(base, p)) == pytest.approx(p)


def test_reset_pose_map_odom():
    """map_odom = medida ∘ inv(pose_odom)  =>  map_odom ∘ pose_odom = medida."""
    pose_odom, medida = (2.05, 0.05, 0.12), (2.40, 0.41, 0.02)
    map_odom = geo.componer(medida, geo.relativa(pose_odom, (0.0, 0.0, 0.0)))
    assert geo.componer(map_odom, pose_odom) == pytest.approx(medida)


def test_calibracion_converge_a_la_escala_real():
    sd, sa = 1.015, 0.98            # escalas reales (como el Simulador: +1,5 % y -2 %)
    cal = Calibrador(alpha=0.35)
    rng = random.Random(7)
    inicio = geo.pose_dock(1)
    for _ in range(16):             # 4 vueltas
        L_cmd, phi_cmd = geo.LADO / cal.cd, (math.pi / 2) / cal.ca
        th = inicio[2] + phi_cmd * sa
        d = L_cmd * sd * (1 + rng.gauss(0, 0.005))
        fin = (inicio[0] + d * math.cos(th), inicio[1] + d * math.sin(th), th)
        cal.actualizar(inicio, fin, L_cmd, phi_cmd)
    assert cal.cd == pytest.approx(sd, abs=0.006)
    assert cal.ca == pytest.approx(sa, abs=0.006)


def test_calibracion_limita_el_paso():
    cal = Calibrador(alpha=1.0, paso_max=0.02)
    cal.actualizar((0, 0, 0), (1.5, 0, 0), 1.0, 0.0)     # medida absurda: escala 1,5
    assert cal.cd == pytest.approx(1.02)
    assert cal.ca == 1.0                                  # giro chico: no se actualiza


@pytest.mark.parametrize("rel", [(-0.05, 0.03, 0.08), (0.04, -0.02, -0.10), (-0.02, -0.04, 0.0),
                                 (0.0, 0.05, 0.05), (0.03, 0.04, -0.05), (-0.06, -0.01, 0.10)])
def test_acople_entra_en_tolerancia(rel):
    """Uniciclo ideal a 30 Hz: debe entrar en <= 3,5 s, lo que deja el pit en 10 s con 6 s de intercambio."""
    ac, (x, y, th), dt = Acople(), rel, 1 / 30
    for _ in range(int(3.5 / dt)):
        if Acople.listo((x, y, th)):
            break
        v, w = ac.comando((x, y, th))
        x += v * math.cos(th) * dt
        y += v * math.sin(th) * dt
        th = geo.wrap(th + w * dt)
    assert Acople.listo((x, y, th)), (x, y, math.degrees(th))


def test_fsm_transiciones_y_limites():
    m = Maquina(0.0)
    m.ir(Estado.NAVEGANDO, 0.0, limite=10.0)
    assert not m.vencido(9.0) and m.vencido(10.5)
    m.ir(Estado.ACOPLANDO, 11.0)
    assert not m.vencido(15.0) and m.vencido(32.0)
    with pytest.raises(TransicionInvalida):
        m.ir(Estado.SALIENDO, 12.0)
