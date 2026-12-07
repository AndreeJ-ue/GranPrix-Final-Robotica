"""Reproduccion historica exclusivamente offline."""
import json
import subprocess
import sys
from pathlib import Path

ruta = Path(__file__).resolve().parent / "evidencias"

historico = json.loads(
    (ruta / "reproduccion_capytown.json").read_text()
)

brazo = json.loads(
    (ruta / "sesion_jetcobot_virtual.json").read_text()
)

assert len(historico) == len(brazo) == 16

mensajes = []

for h, b in zip(historico, brazo):
    s = h["solicitud"]

    assert s["estacion"] == b["estacion"]
    assert s["pieza"] == b["entrada"]
    assert h["respuesta"]["pieza_dejo"] == b["salida"]

    mensajes.append({
        "solicitud": s,
        "resultado_simulado": {
            "ok": b["ok"],
            "tiempo_s": b["tiempo_modelado_s"]
        }
    })

proceso = subprocess.run(
    [sys.executable, "-m", "app_equipo.servicio_offline"],
    input="\n".join(json.dumps(m) for m in mensajes) + "\n",
    text=True,
    capture_output=True,
    check=True,
    timeout=15
)

respuestas = [
    json.loads(linea)
    for linea in proceso.stdout.splitlines()
]

assert len(respuestas) == 16

print("JETCOBOT - LABORATORIO OFFLINE")

for m, r in zip(mensajes, respuestas):
    print(
        m["solicitud"]["estacion"],
        "ACEPTADO" if r["ok"] else r["error"]
    )

aceptados = sum(r["ok"] for r in respuestas)

print("\nRESPUESTAS:", len(respuestas))
print("ACEPTADOS:", aceptados)
print("RECHAZADOS:", 16 - aceptados)
print("CUMPLIMIENTO TEMPORAL:", aceptados == 16)
print("VALIDACION FISICA: NO")
