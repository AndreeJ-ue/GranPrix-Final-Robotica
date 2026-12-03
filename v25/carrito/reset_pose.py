"""GranPrix: geometría de localización, sin publicar TF ni mover motores.
Convención T_A_B transforma coordenadas expresadas en B al marco A.
Metros, radianes; matrices 4x4 para cámara, SE(2) para el chasis.
"""
import argparse
from math import atan2, cos, sin, hypot, degrees
import numpy as np
from .navegacion import Pose, normalizar_angulo


def componer(a, b):
    """T_A_B * T_B_C, representadas por poses planas."""
    c, s = cos(a.theta), sin(a.theta)
    return Pose(a.x+c*b.x-s*b.y, a.y+s*b.x+c*b.y,
                normalizar_angulo(a.theta+b.theta))


def inversa(p):
    c, s = cos(p.theta), sin(p.theta)
    return Pose(-c*p.x-s*p.y, s*p.x-c*p.y, normalizar_angulo(-p.theta))


def calcular_reset(map_base, odom_base):
    """T_map_odom = T_map_base * inv(T_odom_base). Misma base e instante."""
    return componer(map_base, inversa(odom_base))


def pose_global(map_odom, odom_base):
    return componer(map_odom, odom_base)


def validar_transformacion(T):
    T = np.asarray(T, dtype=float)
    if T.shape != (4,4) or not np.isfinite(T).all():
        raise ValueError('Transformación 4x4 inválida')
    R = T[:3,:3]
    if (not np.allclose(T[3], [0,0,0,1], atol=1e-8, rtol=0)
        or not np.allclose(R.T @ R, np.eye(3), atol=1e-6, rtol=0)
        or not np.isclose(np.linalg.det(R),1,atol=1e-6,rtol=0)):
        raise ValueError('No es una transformación rígida SE(3)')
    return T


def inversa_3d(T):
    T = validar_transformacion(T)
    R = T[:3,:3]
    inv = np.eye(4)
    inv[:3,:3] = R.T
    inv[:3,3] = -R.T @ T[:3,3]
    return inv


def matriz_pose(p, z=0.):
    c, s = cos(p.theta), sin(p.theta)
    T = np.array([[c,-s,0,p.x],[s,c,0,p.y],[0,0,1,z],[0,0,0,1]], dtype=float)
    return validar_transformacion(T)


def pose_desde_tag(medicion, map_tag, base_camara, id_esperado):
    """Convierte solvePnP (T_camara_tag) a T_map_base.
    map_tag: pose 3D conocida del tag (x derecha, y abajo, z hacia dentro).
    base_camara: extrínseca del marco óptico respecto a la base.
    La medición debe ser reciente y validada por el llamador; no es un nodo ROS.
    """
    import cv2
    if id_esperado not in (1,2,3,4) or medicion.id != id_esperado:
        raise ValueError('Tag no corresponde a la estación esperada')
    if (not np.isfinite([medicion.x,medicion.y,medicion.z,medicion.error_px]).all()
        or medicion.z <= 0 or not 0 <= medicion.error_px <= 2):
        raise ValueError('Medición inválida')
    r = np.asarray(medicion.rvec,dtype=float)
    if r.shape != (3,) or not np.isfinite(r).all():
        raise ValueError('Rotación inválida')
    cam_tag = np.eye(4)
    cam_tag[:3,:3] = cv2.Rodrigues(r)[0]
    cam_tag[:3,3] = [medicion.x,medicion.y,medicion.z]
    map_base = validar_transformacion(map_tag) @ inversa_3d(cam_tag) @ inversa_3d(base_camara)
    R = map_base[:3,:3]
    # Chasis plano: rechazar inclinación pronunciada antes de proyectar a SE(2).
    if R[2,2] < cos(np.deg2rad(15)):
        raise ValueError('Inclinación de base incompatible con el modelo plano')
    return Pose(float(map_base[0,3]),float(map_base[1,3]),atan2(R[1,0],R[0,0]))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--demo',action='store_true',required=True)
    p.parse_args()
    # Ejemplo inventado: no consume /sim/pose ni datos ROS.
    odom=Pose(1.,1.,0.)
    medida=Pose(.75,1.63,-.0455)
    correccion=calcular_reset(medida,odom)
    corregida=pose_global(correccion,odom)
    print('DEMO MATEMÁTICA (poses de ejemplo, sin ROS 2)')
    for nombre,pose in [('Pose odom',odom),('Medición externa',medida),('map -> odom',correccion),('Pose global corregida',corregida)]:
        print(f'{nombre}: x={pose.x:.4f} m, y={pose.y:.4f} m, yaw={degrees(pose.theta):.2f} deg')
    print(f'Diferencia antes: {100*hypot(odom.x-medida.x,odom.y-medida.y):.2f} cm')
    print(f'Residuo algebraico después: {100*hypot(corregida.x-medida.x,corregida.y-medida.y):.6f} cm')
    print('El residuo solo verifica la fórmula, no mide precisión física.')

if __name__=='__main__':
    main()
