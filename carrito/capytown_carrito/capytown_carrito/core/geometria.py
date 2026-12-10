"""Geometría del circuito GranPrix (sin rclpy).

Marco `map`: origen en la esquina de la zona de 2,8 x 2,8 m (ruta de 2,0 m por lado), x hacia E2, y hacia E4, metros.
Pose = (x, y, th) con th en radianes.
"""
import math

DOCKS = {1: (0.40, 0.40), 2: (2.40, 0.40), 3: (2.40, 2.40), 4: (0.40, 2.40)}
LADO = 2.0   # m entre docks consecutivos


def fijar_lado(lado: float):
    """Distancia real entre cruces (10 dic: la pista parece de 1,5 m y no de 2,0)."""
    global LADO
    LADO = float(lado)
    a, b = 0.40, 0.40 + LADO
    DOCKS.update({1: (a, a), 2: (b, a), 3: (b, b), 4: (a, b)})


RUMBO_LLEGADA = {1: -math.pi / 2, 2: 0.0, 3: math.pi / 2, 4: math.pi}
SIGUIENTE = {1: 2, 2: 3, 3: 4, 4: 1}

TOL_POS = 0.04             # m, acople válido
TOL_ANG = math.radians(6)  # rad


def wrap(a: float) -> float:
    """Ángulo en [-pi, pi]."""
    return math.atan2(math.sin(a), math.cos(a))


def pose_dock(n: int):
    """Pose nominal del carrito acoplado en el dock n."""
    x, y = DOCKS[n]
    return (x, y, RUMBO_LLEGADA[n])


def componer(base, rel):
    """Pose `rel`, expresada en el marco `base`, llevada al marco del mundo."""
    bx, by, bt = base
    rx, ry, rt = rel
    c, s = math.cos(bt), math.sin(bt)
    return (bx + c * rx - s * ry, by + s * rx + c * ry, wrap(bt + rt))


def relativa(base, pose):
    """Inversa de `componer`: `pose` del mundo expresada en el marco `base`."""
    bx, by, bt = base
    dx, dy = pose[0] - bx, pose[1] - by
    c, s = math.cos(bt), math.sin(bt)
    return (c * dx + s * dy, -s * dx + c * dy, wrap(pose[2] - bt))


def error_dock(pose, n: int):
    """(error de posición en m, error de ángulo en rad, con signo) respecto al dock n."""
    x, y = DOCKS[n]
    return math.hypot(pose[0] - x, pose[1] - y), wrap(pose[2] - RUMBO_LLEGADA[n])


def en_tolerancia(pose, n: int, tol_pos=TOL_POS, tol_ang=TOL_ANG) -> bool:
    e_pos, e_ang = error_dock(pose, n)
    return e_pos <= tol_pos and abs(e_ang) <= tol_ang
