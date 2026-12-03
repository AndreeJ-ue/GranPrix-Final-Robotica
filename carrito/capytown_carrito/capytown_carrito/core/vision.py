"""Pose del carrito en el marco del dock a partir de una imagen del AprilTag (sin rclpy).

Cadena:  imagen -> esquinas del tag (cv2.aruco, 36h11) -> solvePnP (IPPE_SQUARE) -> tag en la
cámara -> tag en la base del carrito -> carrito en el dock.

Marcos (3D):
  cámara  x a la derecha, y hacia abajo, z hacia adelante (OpenCV)
  tag     x a la derecha, y hacia arriba, z saliendo de la cara impresa hacia quien lo mira
  base    x adelante, y a la izquierda, z arriba (REP-103), origen en el centro del carrito
Marcos (2D, en el piso):
  dock    origen en la cruz, x en la dirección de llegada, y a la izquierda
  La "pose 2D" de un tag es (x, y, psi), con psi = rumbo de su normal (hacia quien lo mira).
  Con el carrito en la cruz y el tag de frente, delante, el tag queda en (d, 0, pi).

Compatible con OpenCV 4.5 (ROS Humble / Ubuntu 22.04) y 4.7+ (ArucoDetector).
"""
import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

import cv2
import numpy as np

from .geometria import componer, relativa, wrap

DICCIONARIO = cv2.aruco.DICT_APRILTAG_36h11


# ------------------------------------------------------------------ cámara y montaje

@dataclass
class Camara:
    K: np.ndarray                      # 3x3
    D: np.ndarray = field(default_factory=lambda: np.zeros(5))   # distorsión (k1, k2, p1, p2, k3)

    @classmethod
    def desde_fov(cls, ancho, alto, fov_h_grados):
        """Aproximación sin calibrar (como --fov-h de la herramienta del curso)."""
        f = (ancho / 2) / math.tan(math.radians(fov_h_grados) / 2)
        return cls(np.array([[f, 0, ancho / 2], [0, f, alto / 2], [0, 0, 1.0]]))

    @classmethod
    def desde_camera_info(cls, k: Sequence[float], d: Sequence[float]):
        return cls(np.array(k, float).reshape(3, 3), np.array(d if len(d) else [0] * 5, float))


@dataclass
class Montaje:
    """Dónde está la cámara en el carrito. MEDIR con regla (fase 1)."""
    x: float = 0.10          # m delante del centro del carrito
    y: float = 0.0           # m a la izquierda
    z: float = 0.10          # m sobre el piso
    cabeceo: float = 0.0     # rad, positivo = mira hacia abajo
    guinada: float = 0.0     # rad, positivo = mira a la izquierda

    def R_base_cam(self):
        # cámara sin girar: z_cam = x_base, x_cam = -y_base, y_cam = -z_base
        r0 = np.array([[0, 0, 1], [-1, 0, 0], [0, -1, 0]], float)
        cp, sp = math.cos(self.cabeceo), math.sin(self.cabeceo)
        cy, sy = math.cos(self.guinada), math.sin(self.guinada)
        ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])     # baja la mirada
        rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
        return rz @ ry @ r0

    def t_base_cam(self):
        return np.array([self.x, self.y, self.z])


# ------------------------------------------------------------------ detección

def diccionario():
    if hasattr(cv2.aruco, "getPredefinedDictionary"):
        return cv2.aruco.getPredefinedDictionary(DICCIONARIO)
    return cv2.aruco.Dictionary_get(DICCIONARIO)


# OpenCV 4.x descarta candidatos muy juntos o anidados y se queda con el más grande. Con un tag
# dentro de un marco negro (los stickers de los cubos del laboratorio) se queda con el marco y no
# detecta nada. Medido en el carrito (OpenCV 4.8.1, 10 fotos, 4 tags a la vista):
#   0,05 (por defecto) -> 0 tags   0,01 -> 4 (una foto 5, repetido)   0,001 -> 9 a 13   0 -> 14 a 16
# Pero en OpenCV 5.0 el 0,01 a veces devuelve un cuadrilátero más chico que el borde del tag (en
# imágenes sintéticas), y eso falsearía la distancia. Por eso dos pasadas: la normal, y solo si falta
# algún tag, otra con 0,01. En OpenCV 4.9+ la segunda casi nunca hace falta.
DISTANCIAS = (0.05, 0.01)


def _detector(min_dist):
    dic = diccionario()
    if hasattr(cv2.aruco, "ArucoDetector"):                    # OpenCV 4.7+
        params = cv2.aruco.DetectorParameters()
    else:                                                      # OpenCV 4.5 (Humble)
        params = cv2.aruco.DetectorParameters_create()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    params.minMarkerDistanceRate = min_dist
    if hasattr(cv2.aruco, "ArucoDetector"):
        det = cv2.aruco.ArucoDetector(dic, params)
        return lambda gris: det.detectMarkers(gris)[:2]
    return lambda gris: cv2.aruco.detectMarkers(gris, dic, parameters=params)[:2]


_DETECTORES = None


def orientar_vertical(esq: np.ndarray) -> np.ndarray:
    """Reordena las 4 esquinas para que la primera sea la de arriba a la izquierda EN LA IMAGEN.

    OpenCV las da según cómo está impreso el tag; si está pegado girado (los cubos del laboratorio
    tienen los tags girados 180°), el modelo "tag vertical y derecho" no calza y el ajuste se va
    lejos. Como los tags van de pie frente a una cámara casi horizontal, basta con mirar la imagen.
    Mantiene el sentido de giro de las esquinas.
    """
    centro = esq.mean(axis=0)
    ang = np.arctan2(esq[:, 1] - centro[1], esq[:, 0] - centro[0])     # arriba-izq ~ -135°
    k = int(np.argmin(np.abs(np.angle(np.exp(1j * (ang + 3 * np.pi / 4))))))
    return np.roll(esq, -k, axis=0)


def detectar(imagen, ids_esperados=(1,)) -> List[Tuple[int, np.ndarray]]:
    """[(id, esquinas 4x2)] en orden: arriba-izq, arriba-der, abajo-der, abajo-izq (en la imagen).
    La segunda pasada solo corre si la primera vio menos tags que `ids_esperados` (en el pit, uno)."""
    global _DETECTORES
    if _DETECTORES is None:
        _DETECTORES = [_detector(d) for d in DISTANCIAS]
    gris = cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY) if imagen.ndim == 3 else imagen
    hallados = {}
    for k, det in enumerate(_DETECTORES):
        if k > 0 and len(hallados) >= len(ids_esperados):
            break                    # la pasada normal ya vio todo lo que interesa
        esquinas, ids = det(gris)
        if ids is None:
            continue
        nuevos = {}                  # en una pasada un tag puede salir repetido: el cuadrilátero más grande
        for i, c in zip(ids.flatten(), esquinas):
            i, c = int(i), np.asarray(c, float).reshape(4, 2)
            if i in hallados:
                continue
            area = abs(cv2.contourArea(c.astype(np.float32)))
            if i not in nuevos or area > nuevos[i][0]:
                nuevos[i] = (area, c)
        hallados.update({i: c for i, (_, c) in nuevos.items()})
    return [(i, orientar_vertical(c)) for i, c in hallados.items()]


# ------------------------------------------------------------------ pose

@dataclass
class PoseTag:
    id: int
    R: np.ndarray          # tag -> cámara
    t: np.ndarray          # centro del tag en la cámara, m
    error_px: float        # error de reproyección medio


def pose_en_camara(esquinas, lado: float, cam: Camara, tag_id: int = -1) -> PoseTag:
    s = lado / 2
    obj = np.array([[-s, s, 0], [s, s, 0], [s, -s, 0], [-s, -s, 0]], float)
    ok, rvec, tvec = cv2.solvePnP(obj, esquinas.astype(float), cam.K, cam.D, flags=cv2.SOLVEPNP_IPPE_SQUARE)
    if not ok:
        raise ValueError("solvePnP no convergió")
    proy, _ = cv2.projectPoints(obj, rvec, tvec, cam.K, cam.D)
    err = float(np.linalg.norm(proy.reshape(4, 2) - esquinas, axis=1).mean())
    return PoseTag(tag_id, cv2.Rodrigues(rvec)[0], tvec.reshape(3), err)


def tag_en_base_2d(p: PoseTag, m: Montaje):
    """(x, y, psi) del tag en el piso, en el marco de la base."""
    R = m.R_base_cam()
    pos = R @ p.t + m.t_base_cam()
    normal = R @ p.R[:, 2]
    return (float(pos[0]), float(pos[1]), math.atan2(normal[1], normal[0]))


def carrito_en_dock(tag_base, T_dock_tag):
    """Pose (dx, dy, dth) del carrito en el dock: T_dock_base = T_dock_tag ∘ inv(T_base_tag)."""
    return componer(T_dock_tag, relativa(tag_base, (0.0, 0.0, 0.0)))


def esquinas_tag_en_base(dock_pose, T_dock_tag, altura_tag, medio_lado):
    """Esquinas 3D (arriba-izq, arriba-der, abajo-der, abajo-izq) del cuadrado del tag en la base,
    con el carrito en `dock_pose` = (dx, dy, dth) y el tag vertical a `altura_tag` del piso."""
    tx, ty, psi = relativa(dock_pose, T_dock_tag)
    z = np.array([math.cos(psi), math.sin(psi), 0.0])       # normal del tag
    y = np.array([0.0, 0.0, 1.0])                            # arriba
    x = np.cross(y, z)
    c = np.array([tx, ty, altura_tag])
    return [c + a * medio_lado * x + b * medio_lado * y for a, b in ((-1, 1), (1, 1), (1, -1), (-1, -1))]


def proyectar_base(puntos_base, cam: Camara, m: Montaje):
    R = m.R_base_cam().T
    pc = np.array([R @ (p - m.t_base_cam()) for p in puntos_base])
    if np.any(pc[:, 2] <= 0.01):
        raise ValueError("punto detrás de la cámara")
    pr, _ = cv2.projectPoints(pc, np.zeros(3), np.zeros(3), cam.K, cam.D)
    return pr.reshape(-1, 2)


def _gauss_newton(residuo, p0, iteraciones=20, h=1e-5):
    p = np.array(p0, float)
    for _ in range(iteraciones):
        r = residuo(p)
        J = np.empty((r.size, p.size))
        for k in range(p.size):
            q = p.copy()
            q[k] += h
            J[:, k] = (residuo(q) - r) / h
        dp = np.linalg.lstsq(J, -r, rcond=None)[0]
        p += dp
        if np.abs(dp).max() < 1e-8:
            break
    return p, float(np.linalg.norm(residuo(p).reshape(-1, 2), axis=1).mean())


def ajustar_en_plano(esquinas, inicial, T_dock_tag, altura_tag, lado, cam, m):
    """Ajusta solo (dx, dy, dth) por mínimos cuadrados de reproyección.

    El carrito anda sobre el piso y el tag está vertical a una altura conocida: quedan 3 incógnitas
    en vez de 6. Con un tag de 6 cm a 28 cm, el giro que da solvePnP solo es ruidoso (±0,7°) y a
    veces sesgado (ambigüedad de un plano visto de frente); por el brazo de ~38 cm hasta el centro
    del carrito, ese giro se vuelve error lateral. Ajustando en el plano, el ruido lateral baja de
    ~0,45 a ~0,03 cm en imágenes sintéticas. Las alturas y el cabeceo deben estar bien: se calibran
    con `calibrar_tag` y `calibrar_cabeceo`. (Dejar libre la altura en cada lectura se probó y
    empeora: se confunde con el giro y da sesgos de 2 cm con el carrito corrido y girado.)
    Devuelve ((dx, dy, dth), error_px).
    """
    def residuo(q):
        pts = esquinas_tag_en_base(q, T_dock_tag, altura_tag, lado / 2)
        return (proyectar_base(pts, cam, m) - esquinas).ravel()

    p, err = _gauss_newton(residuo, inicial)
    return (float(p[0]), float(p[1]), wrap(float(p[2]))), err


# ------------------------------------------------------------------ calibración (fase 1)

def calibrar_tag(esquinas_lista, pose_conocida, T_dock_tag, altura_tag, lado, cam, m):
    """Pose real del tag en el dock y su altura, con el carrito parado en una pose conocida (la cruz).

    Ajusta (x, y, psi) del tag y su altura relativa a la cámara con varias imágenes a la vez.
    Absorbe el error de medir el tag con regla y la posición de la cámara en el carrito.
    Hacerlo en cada dock: los tags de las 4 estaciones no quedarán pegados igual.
    Devuelve (T_dock_tag, altura_tag).
    """
    T, h, _ = _ajustar_tag([(e, pose_conocida) for e in esquinas_lista], T_dock_tag, altura_tag, lado, cam, m)
    return T, h


def _ajustar_tag(observaciones, T_dock_tag, altura_tag, lado, cam, m):
    """(T, h, error_px) del tag que mejor explica [(esquinas, pose conocida)]."""
    obs = [(np.asarray(e, float), pose) for e, pose in observaciones]

    def residuo(q):
        T, h = (q[0], q[1], q[2]), q[3]
        return np.concatenate([(proyectar_base(esquinas_tag_en_base(pose, T, h, lado / 2), cam, m) - e).ravel()
                               for e, pose in obs])

    p, err = _gauss_newton(residuo, [*T_dock_tag, altura_tag], iteraciones=30)
    return (float(p[0]), float(p[1]), wrap(float(p[2]))), float(p[3]), err


def calibrar_cabeceo(observaciones, T_dock_tag, altura_tag, lado, cam, m, rango=math.radians(15), paso=math.radians(0.5)):
    """Cabeceo de la cámara, junto con la pose y la altura del tag, a partir de fotos en poses conocidas.

    observaciones: [(esquinas, (dx, dy, dth) conocida)], con el carrito corrido de lado y girado
    unos grados además de en la cruz: con el carrito solo en la cruz el cabeceo se confunde con la
    altura del tag. Un cabeceo mal puesto por 3° da ~3 cm y ~4° de error lejos de la cruz, y
    también ~4 px de error de reproyección (el Medidor descarta esas lecturas).
    Busca en una grilla gruesa y luego afina. Devuelve (cabeceo, T_dock_tag, altura_tag).
    """
    from dataclasses import replace

    def ajuste(cab):
        return _ajustar_tag(observaciones, T_dock_tag, altura_tag, lado, cam, replace(m, cabeceo=float(cab)))

    mejor = min(np.arange(-rango, rango + paso / 2, paso), key=lambda c: ajuste(c)[2])
    fino = min(np.arange(mejor - paso, mejor + paso, math.radians(0.05)), key=lambda c: ajuste(c)[2])
    T, h, _ = ajuste(fino)
    return float(fino), T, h


@dataclass
class Medidor:
    """Imagen -> (dx, dy, dth) en el dock `dock` (= id del tag). Descarta lecturas dudosas."""
    cam: Camara
    montaje: Montaje
    T_dock_tag: Tuple[float, float, float] = (0.38, 0.0, math.pi)   # MEDIR en la zona
    altura_tag: float = 0.10                                        # centro del tag sobre el piso: MEDIR
    lado: float = 0.06
    error_max_px: float = 1.5
    ids_validos: Tuple[int, ...] = (1, 2, 3, 4)                      # o (0, 1, 2, 3): pregunta al docente
    en_plano: bool = True

    def medir(self, imagen, dock: Optional[int] = None, detecciones=None):
        """Devuelve (id, (dx, dy, dth), error_px) del tag más cercano, o None.
        `detecciones` evita detectar dos veces si ya se hizo (ver config_vision.medir_cualquier_dock)."""
        mejores = []
        for tag_id, esq in (detectar(imagen) if detecciones is None else detecciones):
            if tag_id not in self.ids_validos or (dock is not None and tag_id != dock):
                continue
            p = pose_en_camara(esq, self.lado, self.cam, tag_id)
            if p.error_px > self.error_max_px:
                continue
            mejores.append((float(np.linalg.norm(p.t)), tag_id, p, esq))
        if not mejores:
            return None
        _, tag_id, p, esq = min(mejores, key=lambda x: x[0])
        pose = carrito_en_dock(tag_en_base_2d(p, self.montaje), self.T_dock_tag)
        err = p.error_px
        if self.en_plano:
            try:
                pose, err = ajustar_en_plano(esq, pose, self.T_dock_tag, self.altura_tag, self.lado, self.cam, self.montaje)
            except (ValueError, np.linalg.LinAlgError):
                return None                  # no convergió (p. ej. punto detrás de la cámara)
            if not np.isfinite(err) or err > self.error_max_px:   # el modelo no calza: montaje o tag mal medidos
                return None
        return tag_id, pose, err


def promediar(lecturas: Sequence[Tuple[float, float, float]]):
    """Mediana por componente (robusta a una lectura mala); el ángulo se promedia como ángulo."""
    xs = sorted(l[0] for l in lecturas)
    ys = sorted(l[1] for l in lecturas)
    ref = lecturas[0][2]
    ths = sorted(ref + wrap(l[2] - ref) for l in lecturas)
    mid = len(lecturas) // 2
    med = (lambda v: v[mid] if len(v) % 2 else (v[mid - 1] + v[mid]) / 2)
    return (med(xs), med(ys), wrap(med(ths)))
