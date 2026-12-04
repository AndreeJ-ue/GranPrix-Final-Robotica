import pytest
from app_equipo.sesion_offline import SesionOffline


def solicitud():
    return {
        "modo": "SIMULACION_OFFLINE",
        "id": "TEST-01",
        "estacion": "E1",
        "pieza": None,
        "pose": {"dx": 0, "dy": 0, "dth": 0}
    }


@pytest.mark.parametrize("ok,tiempo,esperado", [
    (True, 5.0, True),
    (False, 5.0, False),
    (True, 20.165, False),
    (True, -1.0, False),
    (True, float("inf"), False),
    (True, "error", False),
])
def test_resultados(ok, tiempo, esperado):
    modelo = SesionOffline()

    r = modelo.evaluar(
        solicitud(),
        {"ok": ok, "tiempo_s": tiempo}
    )

    assert r["ok"] == esperado

    stock = modelo.adaptador.estaciones["E1"].disponibles["A"]
    assert stock == (3 if esperado else 4)


def test_duplicado():
    modelo = SesionOffline()
    datos = {"ok": True, "tiempo_s": 5.0}

    assert modelo.evaluar(solicitud(), datos)["ok"]
    assert not modelo.evaluar(solicitud(), datos)["ok"]

    assert modelo.adaptador.estaciones["E1"].disponibles["A"] == 3
