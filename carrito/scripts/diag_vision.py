#!/usr/bin/env python3
"""Diagnostico de la vision: en que paso se descarta cada foto.

Correr en el contenedor (con entorno.sh cargado) y con vision_tag DETENIDO (usa la camara):
    python3 /root/yahboomcar_ws/eq05/diag_vision.py
    python3 /root/yahboomcar_ws/eq05/diag_vision.py --config /root/yahboomcar_ws/eq05/config/vision.yaml --n 5
"""
import argparse
import math
import time

import cv2
import numpy as np

from capytown_carrito.core import config_vision as cv
from capytown_carrito.core.vision import (ajustar_en_plano, carrito_en_dock, detectar, pose_en_camara,
                                          tag_en_base_2d)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--config", default="/root/yahboomcar_ws/eq05/config/vision.yaml")
    a.add_argument("--n", type=int, default=5)
    a.add_argument("--dispositivo", default="/dev/video0")
    a.add_argument("--guardar", default="", help="ruta .jpg para guardar la ultima foto (puede tener personas)")
    a.add_argument("--cabeceo", type=float, default=None, help="grados, positivo = mira hacia abajo (reemplaza el del yaml)")
    a.add_argument("--resumen", action="store_true", help="una linea por foto: solvePnP y ajuste plano")
    o = a.parse_args()

    cfg = cv.cargar(o.config)
    if o.cabeceo is not None:
        cfg["montaje"]["cabeceo"] = math.radians(o.cabeceo)
    print(f"config: lado {cfg['lado']}  ids_validos {cfg['ids_validos']}  error_max_px {cfg['error_max_px']}")
    print(f"montaje {cfg['montaje']}")
    print(f"dock1 {cfg['docks'][1]}")
    print(f"camara: {'K de vision.yaml' if cfg.get('camara') else 'SIN K: se usa fov_h ' + str(cfg['fov_h'])}")

    cap = cv2.VideoCapture(o.dispositivo, cv2.CAP_V4L2)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    if not cap.isOpened():
        print("NO SE PUDO ABRIR LA CAMARA (vision_tag sigue corriendo?)")
        return
    for _ in range(10):
        cap.read()
    cam = None
    medidores = None
    img = None
    for k in range(o.n):
        ok, img = cap.read()
        if not ok:
            print("fallo al leer la camara")
            continue
        gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        if cam is None:
            cam = cv.camara(cfg, gris.shape[1], gris.shape[0])
            medidores = cv.medidores(cfg, cam)
            print(f"imagen {gris.shape[1]}x{gris.shape[0]}  brillo medio {gris.mean():.0f}")
        det = detectar(gris, ids_esperados=(1, 2, 3, 4))
        print(f"\n--- foto {k + 1}: {len(det)} tag(s): {[i for i, _ in det]}")
        for tag_id, esq in det:
            lado_px = float(np.mean([np.linalg.norm(esq[j] - esq[(j + 1) % 4]) for j in range(4)]))
            centro = esq.mean(axis=0)
            print(f"  id {tag_id}: lado {lado_px:.0f} px, centro ({centro[0]:.0f}, {centro[1]:.0f})")
            if tag_id not in cfg["ids_validos"]:
                print("    DESCARTE: id fuera de ids_validos")
                continue
            if tag_id not in medidores:
                print("    DESCARTE: no hay dock con ese id")
                continue
            for lado in (cfg["lado"], 0.03 if cfg["lado"] != 0.03 else 0.06):
                p = pose_en_camara(esq, lado, cam, tag_id)
                print(f"    solvePnP lado {lado}: distancia camara-tag {np.linalg.norm(p.t) * 100:.1f} cm, "
                      f"err {p.error_px:.2f} px")
            alt = cv.camara({"camara": None, "fov_h": 70.0}, gris.shape[1], gris.shape[0])
            p = pose_en_camara(esq, cfg["lado"], alt, tag_id)
            print(f"    con K nominal (fov 70, centro de la imagen): distancia {np.linalg.norm(p.t) * 100:.1f} cm, "
                  f"err {p.error_px:.2f} px")
            m = medidores[tag_id]
            p = pose_en_camara(esq, m.lado, cam, tag_id)
            if o.resumen:
                ini = carrito_en_dock(tag_en_base_2d(p, m.montaje), m.T_dock_tag)
                try:
                    pl, e = ajustar_en_plano(esq, ini, m.T_dock_tag, m.altura_tag, m.lado, cam, m.montaje)
                    pl = f"dx {pl[0] * 100:+.1f} dy {pl[1] * 100:+.1f} dth {math.degrees(pl[2]):+.1f} (err {e:.1f} px)"
                except (ValueError, np.linalg.LinAlgError) as ex:
                    pl = f"no converge ({ex})"
                print(f"  RESUMEN pnp: dx {ini[0] * 100:+.1f} dy {ini[1] * 100:+.1f} dth {math.degrees(ini[2]):+.1f} | plano: {pl}")
                continue
            if p.error_px > m.error_max_px:
                print(f"    DESCARTE: err solvePnP {p.error_px:.2f} > {m.error_max_px}")
            ini = carrito_en_dock(tag_en_base_2d(p, m.montaje), m.T_dock_tag)
            print(f"    pose solvePnP: dx {ini[0] * 100:.1f} cm, dy {ini[1] * 100:.1f} cm, dth {math.degrees(ini[2]):.1f} deg")
            try:
                pose, err = ajustar_en_plano(esq, ini, m.T_dock_tag, m.altura_tag, m.lado, cam, m.montaje)
                estado = "OK" if np.isfinite(err) and err <= m.error_max_px else f"DESCARTE: err plano > {m.error_max_px}"
                print(f"    ajuste plano: dx {pose[0] * 100:.1f} cm, dy {pose[1] * 100:.1f} cm, "
                      f"dth {math.degrees(pose[2]):.1f} deg, err {err:.2f} px -> {estado}")
            except (ValueError, np.linalg.LinAlgError) as e:
                print(f"    DESCARTE: ajuste plano no converge ({e})")
        res = cv.medir_cualquier_dock(medidores, gris)
        print(f"  resultado de vision_tag: {res}")
        time.sleep(0.3)
    if o.guardar and img is not None:
        cv2.imwrite(o.guardar, img)
        print(f"foto guardada en {o.guardar}")
    cap.release()


if __name__ == "__main__":
    main()
