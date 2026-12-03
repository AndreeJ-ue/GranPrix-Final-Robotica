#!/usr/bin/env python3
"""capturar: toma fotos con la cámara del carrito para calibrar y probar la visión (fase 1).

No usa ROS: abre /dev/video0 directo, igual que vision_tag. Por eso **vision_tag no debe estar
corriendo** (la cámara la abre un solo proceso a la vez).

    python3 -m capytown_carrito.capturar --carpeta /root/yahboomcar_ws/eq05/fotos/cruz_d1 \
        --n 20 --cada 0.5 --prefijo dock1_dx+0.000_dy+0.000_th+0.0
    (o: ros2 run capytown_carrito capturar --carpeta ... )

`--prefijo` lleva la pose real medida con regla (ver calibrar_vision.py). Para el tablero de
ajedrez usar --cada 2 y mover el tablero entre fotos. Se guardan en gris, PNG sin pérdida.
Después de cada foto dice si ve un tag y, con --config, una pose aproximada (para acomodar el
carrito sin abrir las fotos). Luego, desde la laptop:
    scp -r pi@10.42.0.1:/home/pi/yahboomcar_ws/eq05/fotos .
"""
import argparse
import math
import sys
import time
from pathlib import Path

import cv2

from .core import config_vision as cfgv
from .core.captura import Captura
from .core.vision import detectar


def main(argv=None):
    p = argparse.ArgumentParser(description="Fotos de la cámara del carrito para la fase 1")
    p.add_argument("--carpeta", required=True)
    p.add_argument("--n", type=int, default=20)
    p.add_argument("--cada", type=float, default=0.5, help="segundos entre fotos")
    p.add_argument("--prefijo", default="foto")
    p.add_argument("--dispositivo", default="/dev/video0")
    p.add_argument("--ancho", type=int, default=1280)
    p.add_argument("--alto", type=int, default=720)
    p.add_argument("--config", help="vision.yaml, para mostrar una pose aproximada")
    a = p.parse_args(argv)

    carpeta = Path(a.carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    disp = int(a.dispositivo) if a.dispositivo.isdigit() else a.dispositivo
    cap = Captura(disp, a.ancho, a.alto).iniciar()
    medidores = None
    try:
        c = cap.esperar(timeout=5)
        if c is None:
            print(f"no llegan imágenes de {a.dispositivo} (¿está corriendo vision_tag u otro programa con la cámara?)")
            return 1
        time.sleep(0.5)                       # deja que la exposición automática se asiente
        print(f"cámara {cap.tam_real[0]}x{cap.tam_real[1]}; guardando {a.n} fotos en {carpeta}")
        if a.config:
            cfg = cfgv.cargar(a.config)
            medidores = cfgv.medidores(cfg, cfgv.camara(cfg, *cap.tam_real))
        n_ult = 0
        for i in range(a.n):
            c = cap.esperar(timeout=3, despues_de=n_ult)
            if c is None:
                print("se cortó la cámara")
                return 1
            n_ult = c.n
            gris = cv2.cvtColor(c.imagen, cv2.COLOR_BGR2GRAY)
            ruta = carpeta / f"{a.prefijo}_{i:03d}.png"
            cv2.imwrite(str(ruta), gris)
            ids = [t for t, _ in detectar(gris)]
            info = f"tags {ids}" if ids else "SIN TAG"
            if medidores and ids:
                r = cfgv.medir_cualquier_dock(medidores, gris)
                if r:
                    info += f" | dock {r[0]}: dx {r[1][0] * 100:+.1f} cm dy {r[1][1] * 100:+.1f} cm dth {math.degrees(r[1][2]):+.1f}° err {r[2]:.2f} px"
                else:
                    info += " | pose descartada (¿calibración?)"
            print(f"{i + 1:3d}/{a.n} {ruta.name}  {info}", flush=True)
            time.sleep(a.cada)
        return 0
    finally:
        cap.detener()


if __name__ == "__main__":
    sys.exit(main())
