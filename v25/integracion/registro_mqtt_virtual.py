"""Registro de mensajes virtuales de solo lectura."""

import csv
import json
from pathlib import Path
from datetime import datetime
from threading import Lock

class RegistroMQTTVirtual:

    def __init__(self, ruta):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(
            parents=True, exist_ok=True
        )
        self.lock = Lock()

        with self.ruta.open("x", newline="") as f:
            csv.writer(f).writerow([
                "fecha", "direccion", "topico",
                "mensaje"
            ])

    def registrar(self, direccion, topico, mensaje):
        if direccion not in ("RX", "TX"):
            raise ValueError("Direccion invalida")

        contenido = json.dumps(
            mensaje, allow_nan=False,
            ensure_ascii=False
        )

        with self.lock:
            with self.ruta.open("a", newline="") as f:
                csv.writer(f).writerow([
                    datetime.now().isoformat(),
                    direccion, topico, contenido
                ])
