r"""Tablero de pits en la laptop, sin ROS ni carrito: el piloto real contra el mundo simulado.

Sirve el mismo web/index.html que puente_web y las mismas rutas (/api/estado, /api/camara.jpg,
/api/comando), con LogicaPiloto + core/mundo.py corriendo en tiempo real (x velocidad). Sirve para
revisar el tablero, ensayar la defensa y mostrarlo sin el carrito. El video es una imagen
sintética del tag (core/escena.py), no la cámara.

    py herramientas/tablero_demo.py            (desde la carpeta del repo)  -> http://127.0.0.1:8080
    py herramientas/tablero_demo.py --x 5 --puerto 8090

Necesita numpy y opencv-python (las mismas dependencias que las pruebas de visión).
"""
import argparse
import json
import math
import sys
import threading
import time
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PAQUETE = RAIZ / "carrito" / "capytown_carrito"
sys.path.insert(0, str(PAQUETE))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from capytown_carrito.core.escena import render  # noqa: E402
from capytown_carrito.core.geometria import pose_dock, relativa  # noqa: E402
from capytown_carrito.core.logica_piloto import LogicaPiloto, Parametros  # noqa: E402
from capytown_carrito.core.mundo import Mundo  # noqa: E402
from capytown_carrito.core.puente import LogicaPuente  # noqa: E402
from capytown_carrito.core.vision import Camara  # noqa: E402

DT = 1 / 30


class Demo:
    def __init__(self, velocidad: float, semilla: int):
        self.x = velocidad
        self.lock = threading.Lock()
        t0 = time.time()
        self.M = Mundo(semilla=semilla, t=t0)
        self.P = LogicaPiloto(Parametros(equipo=5, vueltas=4, k_rumbo=2.0))
        self.L = LogicaPuente(5, modo="demo")
        self.t_inicio_carrera = None
        self.vigilante = "ok"
        self.vw = (0.0, 0.0)
        self.n_pits = 0
        self.cam = Camara.desde_fov(854, 480, 70)
        self.foto = self._jpg(self._negro("esperando inicio"))
        self.t_foto = 0.0
        self._carrera()
        self.P.turno({"autorizado": True, "tanda": "DEMO"})
        self.L.desde_ros("/granprix/turno", json.dumps({"autorizado": True, "tanda": "DEMO"}), t0)
        self.L.desde_ros("/granprix/bandera", "verde", t0)
        self.L.bateria(78)

    # ------------------------------------------------------------ simulación
    def _carrera(self):
        t = self.M.t
        fase = "fin" if self.P.estado.value == "FIN" else "carrera"
        msg = {"tanda": "DEMO", "fase": fase, "equipos": [5],
               "t_carrera": 0.0 if self.t_inicio_carrera is None else t - self.t_inicio_carrera}
        self.P.carrera(msg)
        self.L.desde_ros("/granprix/estado", json.dumps(msg), t)

    def paso(self):
        M, P, L = self.M, self.P, self.L
        t = M.t
        P.odom(M.odom, t)
        P.imu(t, M.leer_imu())
        L.muestra("imu", t)
        lect = M.leer_tag()
        if lect:
            P.tag(t, *lect, ahora=t)
            L.tag(t - 0.04, t)
        for n, msg in M.eventos_estacion():
            P.resultado_estacion(n, msg)
            L.desde_ros("/estacion/resultado", json.dumps({"n": n, "msg": msg}), t)
        M.actualizar_estaciones(DT)
        for n, est in M.estado_est.items():
            P.estacion_estado(n, {"estado": est})
            L.desde_ros("/estacion/estado", json.dumps({"n": n, "msg": {"estado": est}}), t)
        v, w, msgs = P.paso(t)
        for canal, m in msgs:
            if canal == "solicitud":
                M.solicitud(m)
            if canal in ("solicitud", "evento", "vuelta"):
                L.registrar(canal, json.dumps(m))
        while self.n_pits < len(P.pits):
            L.pit(json.dumps(asdict(P.pits[self.n_pits])))
            self.n_pits += 1
        if self.vigilante != "ok":
            v = w = 0.0
        self.vw = (v, w)
        L.odometria(v, w, t)
        L.estado_piloto(json.dumps(P.resumen()), t)
        L.estado_vision(json.dumps({"fps": 25.0, "ms": 18.0, "descartes": 0}), t)
        L.vigilante(self.vigilante)
        self._carrera()
        M.mover(v, w, DT)

    def _negro(self, texto):
        img = np.full((480, 854), 24, np.uint8)
        cv2.putText(img, texto, (24, 250), cv2.FONT_HERSHEY_SIMPLEX, 1.0, 140, 2)
        return img

    def _jpg(self, gris):
        ok, buf = cv2.imencode(".jpg", gris, [cv2.IMWRITE_JPEG_QUALITY, 70])
        return buf.tobytes() if ok else None

    def video(self):
        """Imagen sintética de lo que vería la cámara (solo cerca de un dock)."""
        with self.lock:
            pose, dock = self.M.pose, self.P.dock
            self.L.muestra("video", self.M.t)
        rel = relativa(pose_dock(dock), pose)
        if -0.6 < rel[0] < 0.25 and abs(rel[1]) < 0.25 and abs(rel[2]) < math.radians(35):
            img = render(rel, dock, cam=self.cam, tam=(854, 480), ruido=3.0, semilla=int(time.time() * 10) % 1000)
            cv2.putText(img, f"SIMULADO  E{dock}", (16, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 255, 2)
        else:
            img = self._negro(f"SIMULADO  en ruta hacia E{dock}")
        return self._jpg(img)

    def correr(self):
        while True:
            t_real = time.time()
            with self.lock:
                for _ in range(max(1, round(self.x))):
                    if self.P.estado.value not in ("FIN",):
                        self.paso()
            espera = DT - (time.time() - t_real)
            if espera > 0:
                time.sleep(espera)

    # ------------------------------------------------------------ tablero
    def comando(self, cmd, subtipo):
        with self.lock:
            t = self.M.t
            self.L.comando(cmd, t, subtipo)
            if cmd == "iniciar":
                self.t_inicio_carrera = t
                self.P.orden("iniciar", t)
            elif cmd == "estop":
                self.vigilante = "estop"
                self.P.vigilante("estop")
            elif cmd == "reanudar":
                self.vigilante = "ok"
                self.P.vigilante("ok")
            elif cmd in ("reset_carrito", "reiniciar_vuelta"):
                self.P.orden(cmd, t)

    def estado(self):
        with self.lock:
            return self.L.tablero(self.M.t)


def servidor(demo: Demo, puerto: int):
    index = PAQUETE / "web" / "index.html"

    class H(BaseHTTPRequestHandler):
        def _r(self, codigo, cuerpo, tipo="application/json"):
            datos = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)

        def do_GET(self):
            ruta = self.path.split("?")[0]
            if ruta in ("/", "/index.html"):
                self._r(200, index.read_bytes(), "text/html; charset=utf-8")
            elif ruta == "/api/estado":
                self._r(200, demo.estado())
            elif ruta == "/api/camara.jpg":
                self._r(200, demo.video(), "image/jpeg")
            else:
                self._r(404, {"error": "no existe"})

        def do_POST(self):
            if self.path != "/api/comando":
                return self._r(404, {"error": "no existe"})
            try:
                largo = int(self.headers.get("Content-Length", 0))
                pedido = json.loads(self.rfile.read(largo) or b"{}")
                demo.comando(pedido.get("cmd"), pedido.get("subtipo", "web"))
            except (ValueError, TypeError) as e:
                return self._r(400, {"error": str(e)})
            self._r(200, {"ok": True})

        def log_message(self, *_):
            pass

    return ThreadingHTTPServer(("127.0.0.1", puerto), H)


def main():
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--puerto", type=int, default=8080)
    a.add_argument("--x", type=float, default=3.0, help="velocidad de la simulación (1 = tiempo real)")
    a.add_argument("--semilla", type=int, default=1)
    args = a.parse_args()
    demo = Demo(args.x, args.semilla)
    threading.Thread(target=demo.correr, daemon=True).start()
    srv = servidor(demo, args.puerto)
    print(f"Tablero demo (SIMULADO, x{args.x:g}): http://127.0.0.1:{args.puerto}   Ctrl+C para salir", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
