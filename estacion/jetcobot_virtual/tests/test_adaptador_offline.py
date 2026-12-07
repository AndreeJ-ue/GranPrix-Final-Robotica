import pytest
from app_equipo.adaptador_offline import AdaptadorOffline

def solicitud():
    return {
        "modo": "SIMULACION_OFFLINE",
        "id": "TEST-01",
        "estacion": "E1",
        "pieza": None,
        "pose": {
            "dx": 0.01,
            "dy": 0.01,
            "dth": 2.0
        }
    }

def test_solicitud_correcta():
    a = AdaptadorOffline()
    r = a.procesar(solicitud())
    assert r["ok"]
    assert r["pieza_dejo"] == "A"

@pytest.mark.parametrize("campo,valor", [
    ("modo", "REAL"),
    ("estacion", "E5"),
    ("id", ""),
    ("pieza", "Z"),
    ("pose", None),
    ("pose", {"dx": float("nan"), "dy": 0, "dth": 0}),
    ("pose", {"dx": 0.05, "dy": 0, "dth": 0}),
    ("pose", {"dx": 0, "dy": 0, "dth": 7}),
])
def test_solicitud_invalida(campo, valor):
    a = AdaptadorOffline()
    s = solicitud()
    s[campo] = valor
    assert not a.procesar(s)["ok"]
    assert a.estaciones["E1"].disponibles["A"] == 4

def test_duplicado():
    a = AdaptadorOffline()
    s = solicitud()
    primero = a.procesar(s)
    segundo = a.procesar(s)
    assert primero == segundo
    assert a.estaciones["E1"].disponibles["A"] == 3
