"""Archivo de calibración de la visión (config/vision.yaml) y conversión de imágenes ROS (sin rclpy).

Un solo YAML con todo lo que sale de la fase 1:
    camara:   K (9 valores), D (5), ancho, alto       <- calibrar_vision.py camara
    montaje:  x, y, z, cabeceo, guinada              <- regla + calibrar_vision.py cabeceo
    docks:    {1: {T: [x, y, psi], altura: h}, ...}   <- calibrar_vision.py tag, uno por dock
    lado, error_max_px, ids_validos
"""
import math

import numpy as np

from .vision import Camara, Medidor, Montaje

POR_DEFECTO = {
    "camara": None,                                   # None: usar camera_info o fov
    "fov_h": 70.0,
    "montaje": {"x": 0.10, "y": 0.0, "z": 0.10, "cabeceo": 0.0, "guinada": 0.0},
    "docks": {n: {"T": [0.38, 0.0, math.pi], "altura": 0.10} for n in (1, 2, 3, 4)},
    "lado": 0.06,
    "error_max_px": 1.5,
    "ids_validos": [1, 2, 3, 4],
    "en_plano": True,                                 # False: pose de solvePnP sola (sin ajuste en el piso)
}


def cargar(ruta=None) -> dict:
    cfg = {k: (dict(v) if isinstance(v, dict) else v) for k, v in POR_DEFECTO.items()}
    if ruta:
        import yaml
        with open(ruta, encoding="utf-8") as f:
            leido = yaml.safe_load(f) or {}
        for k, v in leido.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
        cfg["docks"] = {int(n): d for n, d in cfg["docks"].items()}
    return cfg


def guardar(cfg: dict, ruta):
    import yaml
    limpio = {k: v for k, v in cfg.items()}
    limpio["docks"] = {int(n): {"T": [round(float(x), 5) for x in d["T"]], "altura": round(float(d["altura"]), 5)}
                       for n, d in cfg["docks"].items()}
    with open(ruta, "w", encoding="utf-8") as f:
        f.write("# Calibración de la visión del carrito eq05. La escribe herramientas/calibrar_vision.py.\n")
        yaml.safe_dump(limpio, f, sort_keys=False, allow_unicode=True)


def camara(cfg, ancho=None, alto=None) -> Camara:
    c = cfg.get("camara")
    if c:
        return Camara(np.array(c["K"], float).reshape(3, 3), np.array(c.get("D", [0] * 5), float))
    return Camara.desde_fov(ancho or 640, alto or 480, cfg["fov_h"])


def medidores(cfg, cam: Camara) -> dict:
    """Un Medidor por dock, cada uno con la pose y la altura de su tag."""
    m = Montaje(**cfg["montaje"])
    return {n: Medidor(cam, m, tuple(d["T"]), d["altura"], cfg["lado"], cfg["error_max_px"], tuple(cfg["ids_validos"]),
                    bool(cfg.get("en_plano", True)))
            for n, d in cfg["docks"].items()}


def medir_cualquier_dock(medidores: dict, gris, detecciones=None):
    """Detecta una vez y mide con la calibración del dock cuyo id se ve. (id, pose, err) o None."""
    from .vision import detectar
    det = detectar(gris) if detecciones is None else detecciones
    ids = [i for i, _ in det if i in medidores]
    if not ids:
        return None
    return medidores[ids[0]].medir(gris, dock=ids[0], detecciones=det)


def medir_docks(medidores: dict, gris, detecciones):
    """Una medición por cada dock cuyo tag se ve, la más cercana primero. 10 dic: en E1 se veía
    también un tag 4, y al publicar solo el primero de la lista se perdían lecturas del 1."""
    res = [medidores[n].medir(gris, dock=n, detecciones=detecciones)
           for n in dict.fromkeys(i for i, _ in detecciones if i in medidores)]
    return sorted((r for r in res if r is not None), key=lambda r: r[1][0] ** 2 + r[1][1] ** 2)


def imagen_gris(encoding: str, alto: int, ancho: int, paso: int, data) -> np.ndarray:
    """sensor_msgs/Image -> gris uint8, sin cv_bridge (evita choques de versión de numpy en el Pi5)."""
    buf = np.frombuffer(bytes(data), np.uint8)
    enc = encoding.lower()
    if enc in ("mono8", "8uc1"):
        return buf.reshape(alto, paso)[:, :ancho].copy()
    if enc in ("bgr8", "rgb8", "8uc3"):
        img = buf.reshape(alto, paso)[:, :ancho * 3].reshape(alto, ancho, 3)
        pesos = (0.114, 0.587, 0.299) if enc != "rgb8" else (0.299, 0.587, 0.114)
        return np.rint(img @ np.array(pesos)).astype(np.uint8)
    if enc in ("yuyv", "yuv422_yuy2"):                                 # Y U Y V
        return buf.reshape(alto, paso)[:, 0:ancho * 2:2].copy()
    if enc in ("uyvy", "yuv422"):                                      # U Y V Y (yuv422 en ROS)
        return buf.reshape(alto, paso)[:, 1:ancho * 2:2].copy()
    raise ValueError(f"encoding no soportado: {encoding}")
