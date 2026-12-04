"""Banco de mensajes JSON exclusivamente offline."""
import json
import subprocess
import sys
from pathlib import Path

ruta = Path("evidencias")

historico = json.loads(
    (ruta / "reproduccion_capytown.json").read_text()
)

brazo = json.loads(
    (ruta / "sesion_jetcobot_virtual.json").read_text()
)

assert len(historico) == len(brazo) == 16

resultados = []

for estacion in ("E1", "E2", "E3", "E4"):

    mensajes = []

    for h, b in zip(historico, brazo):
        s = h["solicitud"]

        assert s["estacion"] == b["estacion"]
        assert s["pieza"] == b["entrada"]

        if s["estacion"] != estacion:
            continue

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
        capture_output=True,
        text=True,
        timeout=15,
        check=True
    )

    respuestas = [
        json.loads(linea)
        for linea in proceso.stdout.splitlines()
    ]

    assert len(respuestas) == len(mensajes) == 4

    fila = {
        "estacion": estacion,
        "solicitudes": len(mensajes),
        "respuestas": len(respuestas),
        "aceptadas": sum(r["ok"] for r in respuestas),
        "rechazadas": sum(not r["ok"] for r in respuestas),
        "detalle": respuestas
    }

    resultados.append(fila)

    print(
        estacion,
        "| Respuestas:", fila["respuestas"],
        "| Aceptadas:", fila["aceptadas"],
        "| Rechazadas:", fila["rechazadas"]
    )

informe = {
    "modo": "LABORATORIO_OFFLINE",
    "procesos_independientes": len(resultados),
    "ejecucion_simultanea": False,
    "validacion_fisica": False,
    "estaciones": resultados
}

(ruta / "estaciones_independientes.json").write_text(
    json.dumps(informe, indent=4)
)

print("\nPROCESOS EVALUADOS:", len(resultados))
print("RESPUESTAS:", sum(r["respuestas"] for r in resultados))
print("EVIDENCIA GUARDADA")
