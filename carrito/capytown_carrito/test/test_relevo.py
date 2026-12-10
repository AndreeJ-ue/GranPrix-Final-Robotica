"""Relevo de odometría del simulador (core/relevo.py): las fallas que se inyectan en WSL."""
import math

import pytest

from capytown_carrito.core.relevo import SALTO, Relevo


def test_normal_pasa_igual():
    assert Relevo().pasar((1.0, 2.0, 0.3)) == pytest.approx((1.0, 2.0, 0.3))


def test_congelar_repite_la_ultima():
    R = Relevo()
    R.pasar((1.0, 0.0, 0.0))
    assert R.pasar((1.5, 0.2, 0.4), "congelar") == pytest.approx((1.0, 0.0, 0.0))


def test_cortar_no_publica():
    assert Relevo().pasar((1.0, 0.0, 0.0), "cortar") is None


def test_saltar_una_vez_y_sigue_desde_ahi():
    R = Relevo()
    a = R.pasar((0.0, 0.0, 0.0), "saltar")
    assert a == pytest.approx(SALTO)
    b = R.pasar((0.1, 0.0, 0.0), "saltar")                 # sigue en "saltar": no salta otra vez
    assert math.hypot(b[0] - a[0], b[1] - a[1]) == pytest.approx(0.1)
    c = R.pasar((0.2, 0.0, 0.0), "normal")                 # vuelve a normal con el salto ya sumado
    assert math.hypot(c[0] - a[0], c[1] - a[1]) == pytest.approx(0.2)
