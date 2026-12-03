"""AprilTag 36h11: imagen -> pose del tag en marco óptico de cámara.
Prueba de laboratorio, no publica /cmd_vel ni calcula aún la pose del chasis.
Metros y radianes. Requiere OpenCV >= 4.8 y numpy.
"""
import argparse
import json
from dataclasses import dataclass, asdict
from pathlib import Path
import cv2
import numpy as np

TAMANO = 0.06

def matriz_camara(fx, fy, cx, cy):
    if not np.isfinite([fx, fy, cx, cy]).all() or min(fx, fy) <= 0:
        raise ValueError('Intrínsecos inválidos')
    return np.array([[fx, 0., cx], [0., fy, cy], [0., 0., 1.]])

def puntos_tag(tamano=TAMANO):
    if not np.isfinite(tamano) or tamano <= 0:
        raise ValueError('Tamaño inválido')
    a = tamano / 2
    # x derecha, y abajo, z hacia dentro del tag cuando se ve de frente.
    return np.array([[-a,-a,0.],[a,-a,0.],[a,a,0.],[-a,a,0.]])

@dataclass(frozen=True)
class MedicionTag:
    id: int
    x: float
    y: float
    z: float
    rvec: tuple
    error_px: float


def estimar_pose(tag_id, esquinas, K, D=None, max_error_px=2.0):
    if tag_id not in (1,2,3,4):
        raise ValueError('ID ajeno al circuito')
    p = np.asarray(esquinas, dtype=np.float64).reshape(4,2)
    K = np.asarray(K, dtype=np.float64)
    D = np.zeros(5) if D is None else np.asarray(D, dtype=np.float64)
    if K.shape != (3,3) or not np.isfinite(K).all() or min(K[0,0], K[1,1]) <= 0 or not np.isfinite(p).all() or not np.isfinite(D).all() or not np.isfinite(max_error_px) or max_error_px <= 0:
        raise ValueError('Datos de cámara inválidos')
    if abs(cv2.contourArea(p.astype(np.float32))) < 25 or not cv2.isContourConvex(p.astype(np.float32)):
        raise ValueError('Tag demasiado pequeño o esquinas degeneradas')
    obj = puntos_tag()
    # IPPE devuelve las dos soluciones de un objeto plano; elegimos la
    # de menor error con todos los puntos delante de la cámara.
    candidatos = []
    # IPPE puede devolver soluciones no finitas en un cuadrado casi frontal.
    # Mantener la solución original cuando sea válida; si no, probar ITERATIVE.
    for metodo in (cv2.SOLVEPNP_IPPE, cv2.SOLVEPNP_ITERATIVE):
        try:
            _, rvecs, tvecs, _ = cv2.solvePnPGeneric(obj, p, K, D, flags=metodo)
        except cv2.error:
            continue
        for r, t in zip(rvecs, tvecs):
            if not np.isfinite(r).all() or not np.isfinite(t).all():
                continue
            R = cv2.Rodrigues(r)[0]
            if np.any((obj @ R.T + t.reshape(3))[:,2] <= 0):
                continue
            proyectados = cv2.projectPoints(obj,r,t,K,D)[0].reshape(4,2)
            error = float(np.sqrt(np.mean(np.sum((proyectados-p)**2,axis=1))))
            if np.isfinite(error) and error <= max_error_px:
                candidatos.append((error, r, t))
        if candidatos:
            break
    if not candidatos:
        raise ValueError('Sin solución válida delante de la cámara')
    error,r,t = min(candidatos,key=lambda c:c[0])
    x,y,z = map(float,t.reshape(3))
    return MedicionTag(int(tag_id),x,y,z,tuple(map(float,r.reshape(3))),error)


def detectar(imagen, K, D=None, esperado=None):
    if imagen is None or imagen.size == 0:
        raise ValueError('Imagen vacía')
    if esperado is not None and esperado not in (1,2,3,4):
        raise ValueError('ID esperado inválido')
    gris = cv2.cvtColor(imagen,cv2.COLOR_BGR2GRAY) if imagen.ndim == 3 else imagen
    dic = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    esquinas, ids, _ = cv2.aruco.ArucoDetector(dic,params).detectMarkers(gris)
    resultados = []
    if ids is None:
        return resultados
    for tag_id,p in zip(ids.ravel(),esquinas):
        if tag_id not in (1,2,3,4) or (esperado is not None and tag_id != esperado):
            continue
        try:
            resultados.append(estimar_pose(int(tag_id),p,K,D))
        except (ValueError, cv2.error):
            continue
    return resultados


def imagen_sintetica(tag_id=2):
    """Imagen de prueba, no una imagen de RViz ni una cámara calibrada real."""
    K = matriz_camara(600,600,320,240)
    dic = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    marker = cv2.aruco.generateImageMarker(dic,tag_id,240)
    r = np.array([0.08,-0.12,0.02]); t = np.array([0.01,0.,0.28])
    dest = cv2.projectPoints(puntos_tag(),r,t,K,None)[0].reshape(4,2).astype(np.float32)
    origen = np.array([[0,0],[239,0],[239,239],[0,239]],np.float32)
    H = cv2.getPerspectiveTransform(origen,dest)
    img = cv2.warpPerspective(marker,H,(640,480),flags=cv2.INTER_NEAREST,borderValue=255)
    return img,K


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--demo',action='store_true'); p.add_argument('--imagen')
    p.add_argument('--id',type=int,default=2,choices=range(1,5))
    for n in ('fx','fy','cx','cy'): p.add_argument('--'+n,type=float)
    p.add_argument('--distorsion',type=float,nargs=5,metavar=('K1','K2','P1','P2','K3'))
    p.add_argument('--salida',default='evidencias/tag_demo.png')
    args=p.parse_args()
    if args.demo and not args.imagen:
        img,K=imagen_sintetica(args.id); D=None
        ruta=Path(args.salida); ruta.parent.mkdir(parents=True,exist_ok=True)
        if not cv2.imwrite(str(ruta),img): raise OSError('No se pudo guardar imagen')
        print('DEMO SINTÉTICA — distancia nominal 0.28 m')
    elif args.imagen and not args.demo and all(getattr(args,n) is not None for n in ('fx','fy','cx','cy')):
        img=cv2.imread(args.imagen); K=matriz_camara(args.fx,args.fy,args.cx,args.cy); D=args.distorsion
        if D is None: print('AVISO: se supone distorsión nula')
    else:
        p.error('Usa --demo o --imagen con --fx --fy --cx --cy')
    m=detectar(img,K,D,esperado=args.id)
    print(json.dumps([asdict(x) for x in m],indent=2))
    return 0 if m else 1

if __name__=='__main__':
    raise SystemExit(main())
