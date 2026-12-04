"""Banco de evaluacion exclusivamente offline."""
import json
from pathlib import Path
from app_equipo import EstrategiaCambio, PoseDock
from app_equipo.brazo import BrazoSimulado
from app_equipo.carrera_virtual import CarreraVirtual

ruta = Path("evidencias")

historico = json.loads(
    (ruta / "reproduccion_capytown.json").read_text()
)

assert len(historico) == 16

carrera = CarreraVirtual()

brazos = {
    e: BrazoSimulado()
    for e in ("E1", "E2", "E3", "E4")
}

registros = []

for h in historico:
    solicitud = h["solicitud"]
    estacion = solicitud["estacion"]

    assert solicitud["pieza"] == carrera.pieza

    brazo = brazos[estacion]

    estrategia = EstrategiaCambio(
        brazo,
        reloj=lambda b=brazo: b.tiempo
    )

    resultado = estrategia.cambiar(
        PoseDock(**solicitud["pose"]),
        solicitud["pieza"]
    )

    coincide = (
        resultado.pieza_dejo ==
        h["respuesta"]["pieza_dejo"]
    )

    respuesta = carrera.evaluar(
        solicitud,
        {
            "ok": resultado.ok and coincide,
            "tiempo_s": resultado.t_cambio
        }
    )

    registros.append({
        "estacion": estacion,
        "tiempo_modelado_s": resultado.t_cambio,
        "respuesta": respuesta,
        "estado": carrera.resumen()
    })

    print(
        estacion,
        round(resultado.t_cambio, 3),
        respuesta
    )

    if not respuesta["ok"]:
        break

informe = {
    "modo": "INTEGRACION_OFFLINE",
    "validacion_fisica": False,
    "resumen": carrera.resumen(),
    "registros": registros
}

(ruta / "integracion_estrategia_directa.json").write_text(
    json.dumps(informe, indent=4)
)

print("\nRESULTADO FINAL")
print(carrera.resumen())
print("EVIDENCIA GUARDADA")
