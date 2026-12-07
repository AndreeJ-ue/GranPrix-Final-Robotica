import subprocess
import sys
import json


def ejecutar(mensajes):
    p = subprocess.run(
        [sys.executable, "-m", "app_equipo.servicio_offline"],
        input="\n".join(mensajes) + "\n",
        capture_output=True,
        text=True,
        timeout=10,
        check=True
    )
    return [
        json.loads(linea)
        for linea in p.stdout.splitlines()
    ]


def mensaje():
    return json.dumps({
        "solicitud": {
            "modo": "SIMULACION_OFFLINE",
            "id": "TEST-01",
            "estacion": "E1",
            "pieza": None,
            "pose": {"dx": 0, "dy": 0, "dth": 0}
        },
        "resultado_simulado": {
            "ok": True,
            "tiempo_s": 5
        }
    })


def test_comunicacion():
    assert ejecutar([mensaje()])[0]["ok"]


def test_json_invalido():
    assert not ejecutar(["{invalido"])[0]["ok"]


def test_mensaje_incompleto():
    assert not ejecutar(["{}"])[0]["ok"]


def test_duplicado():
    r = ejecutar([mensaje(), mensaje()])
    assert r[0]["ok"]
    assert not r[1]["ok"]


def test_recuperacion_formato():
    r = ejecutar(["{invalido", mensaje()])
    assert not r[0]["ok"]
    assert r[1]["ok"]
