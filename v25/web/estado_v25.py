"""Monitor central V25 de solo lectura. Sin control de hardware."""

import json
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime

BASE = Path(__file__).resolve().parent.parent

def consultar(puerto, ruta):
    try:
        with urlopen(
            f"http://127.0.0.1:{puerto}{ruta}",
            timeout=2
        ) as respuesta:
            return json.load(respuesta)
    except Exception:
        return None

def estado():
    telemetria = consultar(8081, "/api/telemetria")
    estaciones = consultar(8083, "/api/estado")

    if telemetria is not None:
        telemetria.pop("trayectoria", None)

    historico = json.loads(
        (BASE / "evidencias/fase27/resumen_avance_v25.json")
        .read_text()
    )

    return {
        "modo": "simulacion_solo_lectura",
        "hora_consulta": datetime.now().isoformat(),
        "telemetria": telemetria,
        "estaciones": estaciones,
        "historico": historico
    }

class Monitor(BaseHTTPRequestHandler):

    def do_GET(self):
        if urlsplit(self.path).path == "/api/resumen":
            datos = json.dumps(
                estado(), allow_nan=False
            ).encode()
            tipo = "application/json"

        elif urlsplit(self.path).path == "/":
            datos = (BASE / "web/v25/index.html").read_bytes()
            tipo = "text/html; charset=utf-8"

        else:
            self.send_error(404)
            return

        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(datos)

if __name__ == "__main__":
    servidor = ThreadingHTTPServer(
        ("127.0.0.1", 8084), Monitor
    )
    print("DASHBOARD V25: http://127.0.0.1:8084/",
          flush=True)
    servidor.serve_forever()
