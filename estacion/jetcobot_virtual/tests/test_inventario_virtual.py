import pytest
from app_equipo.inventario_virtual import InventarioVirtual

@pytest.mark.parametrize("estacion,entrada,salida", [
    ("E1", None, "A"),
    ("E2", "A", "B"),
    ("E3", "B", "C"),
    ("E4", "C", None),
])
def test_roles(estacion, entrada, salida):
    inventario = {salida: 1} if salida else {}
    modelo = InventarioVirtual(estacion, inventario)
    r = modelo.intercambiar("01", entrada)
    assert r["ok"]
    assert r["pieza_dejo"] == salida

def test_duplicado():
    modelo = InventarioVirtual("E2", {"B": 2})
    r = modelo.intercambiar("01", "A")
    assert modelo.intercambiar("01", "A") == r
    assert modelo.disponibles["B"] == 1
    assert modelo.recibidas["A"] == 1

def test_conflicto():
    modelo = InventarioVirtual("E2", {"B": 2})
    modelo.intercambiar("01", "A")
    assert not modelo.intercambiar("01", "C")["ok"]

def test_agotamiento():
    modelo = InventarioVirtual("E2", {})
    assert not modelo.intercambiar("01", "A")["ok"]
    assert not modelo.recibidas

def test_pieza_incorrecta():
    modelo = InventarioVirtual("E2", {"B": 2})
    assert not modelo.intercambiar("01", "C")["ok"]
    assert modelo.disponibles["B"] == 2

def test_cuatro_vueltas():
    modelos = {
        "E1": InventarioVirtual("E1", {"A": 4}),
        "E2": InventarioVirtual("E2", {"B": 4}),
        "E3": InventarioVirtual("E3", {"C": 4}),
        "E4": InventarioVirtual("E4", {})
    }
    pieza = None
    for vuelta in range(4):
        for nombre, modelo in modelos.items():
            r = modelo.intercambiar(
                f"{vuelta}-{nombre}", pieza
            )
            assert r["ok"]
            pieza = r["pieza_dejo"]
        assert pieza is None

    assert modelos["E2"].recibidas["A"] == 4
    assert modelos["E3"].recibidas["B"] == 4
    assert modelos["E4"].recibidas["C"] == 4

    assert all(
        sum(m.disponibles.values()) == 0
        for m in modelos.values()
    )
