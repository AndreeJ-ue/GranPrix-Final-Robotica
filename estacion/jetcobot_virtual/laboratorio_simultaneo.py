"""Evaluacion concurrente de datos historicos.
Sin hardware, ROS, MQTT ni actuadores.
"""
import json
import subprocess
import sys
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

ruta = Path("evidencias")

historico = json.loads(
    (ruta / "reproduccion_capytown.json").read_text()
)

brazo = json.loads(
    (ruta / "sesion_jetcobot_virtual.json").read_text()
)

assert len(historico) == len(brazo) == 16

def evaluar_estacion(estacion):
    mensajes = []

    for h, b in zip(historico, brazo):
        s = h["solicitud"]

        assert s["estacion"] == b["estacion"]
        assert s["pieza"] == b["entrada"]

        if s["estacion"] == estacion:
            mensajes.append({
                "solicitud": s,
                "resultado_simulado": {
                    "ok": b["ok"],
                    "tiempo_s": b["tiempo_modelado_s"]
                }
            })

    inicio = time.monotonic()

    p = subprocess.run(
        [sys.executable, "-m", "app_equipo.servicio_offline"],
        input="\n".join(json.dumps(m) for m in mensajes) + "\n",
        capture_output=True,
        text=True,
        timeout=15,
        check=True
    )

    fin = time.monotonic()

    respuestas = [
        json.loads(linea)
        for linea in p.stdout.splitlines()
    ]

    assert len(respuestas) == len(mensajes) == 4

    return {
        "estacion": estacion,
        "respuestas": len(respuestas),
        "aceptadas": sum(r["ok"] for r in respuestas),
        "rechazadas": sum(not r["ok"] for r in respuestas),
        "inicio_proceso": inicio,
        "fin_proceso": fin,
        "duracion_software_s": round(fin - inicio, 4),
        "detalle": respuestas
    }

inicio = time.monotonic()

with ThreadPoolExecutor(max_workers=4) as pool:
    resultados = list(pool.map(
        evaluar_estacion,
        ["E1", "E2", "E3", "E4"]
    ))

duracion = time.monotonic() - inicio

solapamiento = (
    max(r["inicio_proceso"] for r in resultados)
    < min(r["fin_proceso"] for r in resultados)
)

for r in resultados:
    print(
        r["estacion"],
        "| Respuestas:", r["respuestas"],
        "| Aceptadas:", r["aceptadas"],
        "| Rechazadas:", r["rechazadas"]
    )

informe = {
    "modo": "LABORATORIO_OFFLINE_CONCURRENTE",
    "procesos": 4,
    "solapamiento_observado": solapamiento,
    "duracion_software_s": round(duracion, 4),
    "validacion_fisica": False,
    "carrera_integrada": False,
    "resultados": resultados
}

(ruta / "laboratorio_simultaneo.json").write_text(
    json.dumps(informe, indent=4)
)

print("\nPROCESOS:", len(resultados))
print("RESPUESTAS:", sum(r["respuestas"] for r in resultados))
print("SOLAPAMIENTO OBSERVADO:", solapamiento)
print("EVIDENCIA GUARDADA")
