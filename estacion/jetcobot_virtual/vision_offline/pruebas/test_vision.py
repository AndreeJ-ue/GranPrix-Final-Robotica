import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1])
)

from detector_visual import generar_imagen, detectar
from robustez_visual import variantes
from consistencia_visual import evaluar_secuencia
from validar_calibracion import validar_matriz
from integracion_visual import comparar_identidad


@pytest.mark.parametrize("tag,pieza", [
    (1, "A"),
    (2, "B"),
    (3, "C")
])
def test_identidad(tag, pieza):
    r = detectar(generar_imagen(tag))
    assert r["ok"]
    assert r["pieza"] == pieza


def test_desconocido():
    r = detectar(generar_imagen(4))
    assert not r["ok"]
    assert r["error"] == "ID_DESCONOCIDO"


def test_imagen_vacia():
    imagen = np.full((480, 640), 255, np.uint8)
    assert detectar(imagen)["error"] == "SIN_MARCADOR"


def test_imagen_invalida():
    assert not detectar(None)["ok"]


@pytest.mark.parametrize("tag", [1, 2, 3])
def test_robustez(tag):
    for imagen in variantes(generar_imagen(tag)).values():
        r = detectar(imagen)
        assert r["ok"]
        assert r["id"] == tag


def test_identidad_constante():
    a = generar_imagen(1)
    assert evaluar_secuencia([a, a, a])["consistente"]


def test_cambio_identidad():
    assert not evaluar_secuencia([
        generar_imagen(1),
        generar_imagen(2)
    ])["consistente"]


def test_secuencia_vacia():
    assert not evaluar_secuencia([])["consistente"]


def test_matriz_valida():
    assert validar_matriz(np.eye(4))["valida"]


def test_matriz_invalida():
    assert not validar_matriz(np.eye(3))["valida"]


def test_reflexion():
    T = np.eye(4)
    T[0, 0] = -1
    assert not validar_matriz(T)["valida"]


@pytest.mark.parametrize("tag,pieza", [
    (1, "A"),
    (2, "B"),
    (3, "C")
])
def test_auditoria_correcta(tag, pieza):
    assert comparar_identidad(
        generar_imagen(tag), pieza
    )["coincide"]


def test_auditoria_incorrecta():
    assert not comparar_identidad(
        generar_imagen(2), "A"
    )["coincide"]


def test_auditoria_desconocida():
    assert not comparar_identidad(
        generar_imagen(4), "C"
    )["coincide"]
