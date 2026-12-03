#!/usr/bin/env python3
"""Calibración y prueba de la visión (fase 1). Trabaja sobre carpetas de fotos: corre en la laptop.

Las fotos las toma el carrito con `ros2 run capytown_carrito capturar` y se copian con scp.
El nombre de cada foto puede llevar la pose real del carrito en el dock, medida con regla:
    dock1_dx+0.000_dy+0.030_th+5.0_007.png      (metros, metros, grados)
Sin pose en el nombre se toma (0, 0, 0): el carrito en la cruz.

    python -m capytown_carrito.calibrar_vision camara  fotos_tablero/ --tablero 9x6 --cuadro 0.025 -c vision.yaml
    python -m capytown_carrito.calibrar_vision tag     fotos_cruz_d1/ --dock 1 -c vision.yaml
    python -m capytown_carrito.calibrar_vision cabeceo fotos_poses_d1/ --dock 1 -c vision.yaml
    python -m capytown_carrito.calibrar_vision medir   fotos_prueba/ --dock 1 -c vision.yaml [--csv salida.csv]

Orden: camara -> (alturas y avance de la cámara con regla en vision.yaml) -> cabeceo (con el dock 1,
fotos en la cruz y en 3 o más poses corridas y giradas) -> tag en los docks 2, 3 y 4 (solo la cruz) -> medir.
El cabeceo es del carrito: se calibra una vez. El tag es de cada dock.
`medir` da el resultado de la fase 1: dispersión < 0,5 cm y < 0,5° en 20 fotos.
"""
import argparse
import csv
import math
import re
import sys
from pathlib import Path

import cv2
import numpy as np

from .core import config_vision as cfgv
from .core import vision as v

PATRON = re.compile(r"dx([+-]?\d*\.?\d+)_dy([+-]?\d*\.?\d+)_th([+-]?\d*\.?\d+)")
EXT = (".png", ".jpg", ".jpeg", ".bmp")


def pose_del_nombre(nombre):
    m = PATRON.search(nombre)
    if not m:
        return (0.0, 0.0, 0.0)
    return (float(m.group(1)), float(m.group(2)), math.radians(float(m.group(3))))


def fotos(carpeta):
    rutas = sorted(p for p in Path(carpeta).iterdir() if p.suffix.lower() in EXT)
    if not rutas:
        raise SystemExit(f"no hay fotos en {carpeta}")
    for r in rutas:
        img = cv2.imread(str(r), cv2.IMREAD_GRAYSCALE)
        if img is not None:
            yield r, img


def _cam(cfg, img):
    return cfgv.camara(cfg, img.shape[1], img.shape[0])


def cmd_camara(a, cfg):
    cols, filas = (int(x) for x in a.tablero.lower().split("x"))
    obj = np.zeros((cols * filas, 3), np.float32)
    obj[:, :2] = np.mgrid[0:cols, 0:filas].T.reshape(-1, 2) * a.cuadro
    pts_obj, pts_img, tam = [], [], None
    for ruta, img in fotos(a.carpeta):
        ok, esq = cv2.findChessboardCorners(img, (cols, filas))
        if not ok:
            print(f"  sin tablero: {ruta.name}")
            continue
        esq = cv2.cornerSubPix(img, esq, (11, 11), (-1, -1), (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 1e-3))
        pts_obj.append(obj)
        pts_img.append(esq)
        tam = img.shape[::-1]
    if len(pts_obj) < 8:
        raise SystemExit(f"solo {len(pts_obj)} fotos con tablero: hacen falta 8 o más (mejor 20)")
    rms, K, D, _, _ = cv2.calibrateCamera(pts_obj, pts_img, tam, None, None)
    cfg["camara"] = {"K": [float(x) for x in K.ravel()], "D": [float(x) for x in D.ravel()[:5]],
                     "ancho": int(tam[0]), "alto": int(tam[1])}
    print(f"{len(pts_obj)} fotos, error RMS {rms:.3f} px (bueno: < 0,5)")
    print(f"fx {K[0, 0]:.1f}  fy {K[1, 1]:.1f}  cx {K[0, 2]:.1f}  cy {K[1, 2]:.1f}")
    return True


def _observaciones(a):
    obs = []
    for ruta, img in fotos(a.carpeta):
        det = [e for i, e in v.detectar(img) if i == a.dock]
        if det:
            obs.append((ruta, img, det[0], pose_del_nombre(ruta.name)))
        else:
            print(f"  sin tag {a.dock}: {ruta.name}")
    if not obs:
        raise SystemExit("ninguna foto con el tag")
    return obs


def cmd_tag(a, cfg):
    obs = _observaciones(a)
    cam, m = _cam(cfg, obs[0][1]), v.Montaje(**cfg["montaje"])
    d = cfg["docks"][a.dock]
    poses = {o[3] for o in obs}
    if len(poses) > 1:
        raise SystemExit("para `tag` todas las fotos deben ser de la misma pose (la cruz)")
    T, h = v.calibrar_tag([o[2] for o in obs], obs[0][3], tuple(d["T"]), d["altura"], cfg["lado"], cam, m)
    print(f"dock {a.dock}: tag en x {T[0]:.4f} m, y {T[1]:+.4f} m, giro {math.degrees(T[2]):.2f}°, "
          f"altura {h:.4f} m (antes {d['T'][0]:.4f}, {d['T'][1]:+.4f}, {math.degrees(d['T'][2]):.2f}°, {d['altura']:.4f})")
    cfg["docks"][a.dock] = {"T": list(T), "altura": h}
    return True


def cmd_cabeceo(a, cfg):
    obs = _observaciones(a)
    if len({o[3] for o in obs}) < 3:
        raise SystemExit("para `cabeceo` hacen falta fotos en 3 poses distintas o más (corrido de lado y girado)")
    cam, m = _cam(cfg, obs[0][1]), v.Montaje(**cfg["montaje"])
    d = cfg["docks"][a.dock]
    cab, T, h = v.calibrar_cabeceo([(o[2], o[3]) for o in obs], tuple(d["T"]), d["altura"], cfg["lado"], cam, m)
    print(f"cabeceo {math.degrees(cab):.2f}° (antes {math.degrees(cfg['montaje']['cabeceo']):.2f}°); "
          f"tag del dock {a.dock}: x {T[0]:.4f}, y {T[1]:+.4f}, giro {math.degrees(T[2]):.2f}°, altura {h:.4f}")
    cfg["montaje"]["cabeceo"] = cab
    cfg["docks"][a.dock] = {"T": list(T), "altura": h}
    return True


def cmd_medir(a, cfg):
    filas = []
    med = None
    for ruta, img in fotos(a.carpeta):
        if med is None:
            med = cfgv.medidores(cfg, _cam(cfg, img))[a.dock]
        real = pose_del_nombre(ruta.name)
        r = med.medir(img, dock=a.dock)
        if r is None:
            filas.append([ruta.name, *real, None, None, None, None])
            continue
        _, (dx, dy, dth), err = r
        filas.append([ruta.name, *real, dx, dy, dth, err])
    ok = [f for f in filas if f[4] is not None]
    print(f"{len(ok)}/{len(filas)} fotos medidas")
    if not ok:
        return False
    arr = np.array([[f[4], f[5], f[6]] for f in ok])
    real = np.array([f[1:4] for f in ok])
    std = arr.std(axis=0)
    sesgo = (arr - real).mean(axis=0)
    print(f"media   dx {arr[:, 0].mean() * 100:+.2f} cm  dy {arr[:, 1].mean() * 100:+.2f} cm  dth {math.degrees(arr[:, 2].mean()):+.2f}°")
    print(f"desv.   dx {std[0] * 100:.2f} cm  dy {std[1] * 100:.2f} cm  dth {math.degrees(std[2]):.2f}°")
    print(f"sesgo   dx {sesgo[0] * 100:+.2f} cm  dy {sesgo[1] * 100:+.2f} cm  dth {math.degrees(sesgo[2]):+.2f}°  (contra la pose del nombre)")
    pasa = std[:2].max() < 0.005 and math.degrees(std[2]) < 0.5 and len(ok) == len(filas)
    print("FASE 1:", "CUMPLE" if pasa else "NO CUMPLE", "(desviación < 0,5 cm y < 0,5°, sin fotos descartadas)")
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["foto", "dx_real", "dy_real", "dth_real", "dx", "dy", "dth", "err_px"])
            w.writerows(filas)
    return False         # no cambia la calibración


def main(argv=None):
    p = argparse.ArgumentParser(description="Calibración y prueba de la visión del carrito (fase 1)")
    p.add_argument("comando", choices=["camara", "tag", "cabeceo", "medir"])
    p.add_argument("carpeta")
    p.add_argument("-c", "--config", required=True, help="vision.yaml; se crea si no existe")
    p.add_argument("--dock", type=int, default=1)
    p.add_argument("--tablero", default="9x6", help="esquinas interiores, columnas x filas")
    p.add_argument("--cuadro", type=float, default=0.025, help="lado del cuadro del tablero en metros")
    p.add_argument("--csv")
    a = p.parse_args(argv)
    ruta = Path(a.config)
    cfg = cfgv.cargar(ruta if ruta.exists() else None)
    cambio = {"camara": cmd_camara, "tag": cmd_tag, "cabeceo": cmd_cabeceo, "medir": cmd_medir}[a.comando](a, cfg)
    if cambio:
        cfgv.guardar(cfg, ruta)
        print(f"guardado en {ruta}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
