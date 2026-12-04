import json
import csv
from pathlib import Path
from copy import deepcopy
from app_equipo.adaptador_offline import AdaptadorOffline

ruta = Path("evidencias")

historico = json.loads(
    (ruta / "reproduccion_capytown.json").read_text()
)

assert len(historico) == 16

resultados = []

for estacion in ("E1", "E2", "E3", "E4"):
    casos = [
        deepcopy(r["solicitud"])
        for r in historico
        if r["solicitud"]["estacion"] == estacion
    ]

    assert len(casos) == 4

    nominal = deepcopy(casos[0])
    nominal["pose"] = {"dx": 0, "dy": 0, "dth": 0}
    casos.append(nominal)

    for numero, solicitud in enumerate(casos, 1):
        modelo = AdaptadorOffline()

        solicitud["id"] = f"FASE4-{estacion}-{numero}"

        respuesta = modelo.procesar(solicitud)

        fila = {
            "estacion": estacion,
            "caso": numero,
            "origen": (
                "HISTORICO" if numero <= 4
                else "SINTETICO"
            ),
            "ok_logico": respuesta["ok"],
            "pieza_entrada": solicitud["pieza"],
            "pieza_salida": respuesta.get("pieza_dejo"),
            "error": respuesta.get("error"),
            "tiempo_validado": False
        }

        resultados.append(fila)

        print(
            estacion, numero,
            fila["origen"],
            "OK" if fila["ok_logico"] else "FALLO"
        )

exitos = sum(r["ok_logico"] for r in resultados)

informe = {
    "fase": 4,
    "modo": "BANCO_OFFLINE",
    "casos": len(resultados),
    "exitos_logicos": exitos,
    "porcentaje_logico": 100 * exitos / len(resultados),
    "validacion_temporal": False,
    "validacion_fisica": False,
    "resultados": resultados
}

(ruta / "fase4_20_casos.json").write_text(
    json.dumps(informe, indent=4)
)

with open(ruta / "fase4_20_casos.csv", "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=resultados[0].keys())
    writer.writeheader()
    writer.writerows(resultados)

print("\nCASOS EVALUADOS:", len(resultados))
print("EXITOS LOGICOS:", exitos)
print("OBJETIVO LOGICO 95%:", exitos >= 19)
print("VALIDACION FISICA: NO")
print("EVIDENCIAS GUARDADAS")
