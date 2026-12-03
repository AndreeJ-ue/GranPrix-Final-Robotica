"""Sensor AprilTag adicional de laboratorio. NO publica cmd_vel ni TF.
El renderizador usa ground truth exclusivamente para construir imágenes;
el detector recibe sólo píxeles e intrínsecos virtuales conocidos.
Marcos: arena_rc1 (map) -> circuito nominal por traslación (-.6,-.6).
No sustituye la cámara física ni el dock_frames.yaml oficial.
"""
import argparse
from array import array
from math import cos, sin, hypot, atan2, degrees, pi
from pathlib import Path
import numpy as np
import cv2
from .navegacion import Pose, DOCKS, normalizar_angulo
from .vision_tag import detectar, matriz_camara, TAMANO
from .reset_pose import matriz_pose, inversa_3d, pose_desde_tag, calcular_reset, pose_global
from .calibracion import Calibrador

ANCHO, ALTO = 640, 480
K = matriz_camara(600., 600., 320., 240.)
MARCO = 'granprix_circuito'
OFFSET = .6
# Cámara virtual horizontal: x óptico derecha, y abajo, z adelante.
BASE_CAM = np.array([[0,0,1,.10],[-1,0,0,0],[0,-1,0,.12],[0,0,0,1]],dtype=float)
DIC = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)

def map_tag(n):
    d = DOCKS[n]; c,s=cos(d.theta),sin(d.theta)
    return np.array([[s,0,c,d.x+.38*c],[-c,0,s,d.y+.38*s],[0,-1,0,.12],[0,0,0,1]],float)

def desde_arena(p):
    return Pose(p.x-OFFSET,p.y-OFFSET,p.theta)

def renderizar(p):
    """Pose de referencia en circuito -> imagen BGR. Sin modelo de oclusión/ruido."""
    imagen=np.full((ALTO,ANCHO),100,np.uint8)
    cam_map=inversa_3d(matriz_pose(p)@BASE_CAM)
    mitad=TAMANO/2; margen=mitad*1.3
    puntos=np.array([[-margen,-margen,0],[margen,-margen,0],[margen,margen,0],[-margen,margen,0]],float)
    for n in DOCKS:
        T=cam_map@map_tag(n); R=T[:3,:3]; t=T[:3,3]
        # Sólo cara delantera y distancias locales al pit.
        if not .12<=t[2]<=.70 or float(t@R[:,2])<=0: continue
        if np.any((puntos@R.T+t)[:,2]<=.05): continue
        esquinas=cv2.projectPoints(puntos,cv2.Rodrigues(R)[0],t,K,None)[0].reshape(4,2).astype(np.float32)
        if np.any(esquinas[:,0]<2) or np.any(esquinas[:,0]>=ANCHO-2) or np.any(esquinas[:,1]<2) or np.any(esquinas[:,1]>=ALTO-2): continue
        # 200 px negros/blancos más 30 px de margen blanco por lado.
        marcador=np.full((260,260),255,np.uint8)
        marcador[30:230,30:230]=cv2.aruco.generateImageMarker(DIC,n,200)
        origen=np.array([[-.5,-.5],[259.5,-.5],[259.5,259.5],[-.5,259.5]],np.float32)
        H=cv2.getPerspectiveTransform(origen,esquinas)
        warp=cv2.warpPerspective(marcador,H,(ANCHO,ALTO),flags=cv2.INTER_NEAREST,borderValue=100)
        mask=cv2.warpPerspective(np.full_like(marcador,255),H,(ANCHO,ALTO),flags=cv2.INTER_NEAREST)
        imagen[mask>0]=warp[mask>0]
    return cv2.cvtColor(imagen,cv2.COLOR_GRAY2BGR)

def medir(imagen, esperado=None):
    """Sólo visión: devuelve (id, pose global de base, error px)."""
    if imagen.shape != (ALTO,ANCHO,3) or imagen.dtype != np.uint8:
        raise ValueError('Formato de cámara virtual incorrecto')
    salida=[]
    for m in detectar(imagen,K,esperado=esperado):
        try:
            p=pose_desde_tag(m,map_tag(m.id),BASE_CAM,m.id)
        except ValueError:
            continue
        if .12<=m.z<=.70:
            salida.append((m.id,p,m.error_px))
    return salida

def demo(salida):
    ruta=Path(salida); ruta.mkdir(parents=True,exist_ok=False)
    medidas={}
    for n,d in DOCKS.items():
        # Llegadas de ejemplo con desplazamiento y ángulo; no datos de carrera.
        p=Pose(d.x+.012*cos(d.theta)+.008*sin(d.theta),d.y+.012*sin(d.theta)-.008*cos(d.theta),d.theta+.035)
        img=renderizar(p)
        if not cv2.imwrite(str(ruta/f'E{n}.png'),img): raise OSError('No se guardó imagen')
        ms=medir(img,n)
        if len(ms)!=1: raise RuntimeError(f'E{n}: detección no válida')
        _,q,e=ms[0]; medidas[n]=q
        print(f'E{n}: ID={n}; x={q.x:.4f}; y={q.y:.4f}; yaw={degrees(q.theta):.2f}°; error_px={e:.3f}; error posición={100*hypot(q.x-p.x,q.y-p.y):.2f} cm')
    # Ejemplo de reset al recibir la medida E2; odom arbitrario, misma base.
    odom=Pose(2.4,.4,0.)
    correccion=calcular_reset(medidas[2],odom)
    print('Reset de ejemplo:',pose_global(correccion,odom))
    # Identificación de escala de un tramo simple: neto de giro y cuerda.
    a,b=medidas[1],medidas[2]; c=Calibrador()
    c.actualizar_distancia(2.04,hypot(b.x-a.x,b.y-a.y))
    c.actualizar_giro(1.60,normalizar_angulo(b.theta-a.theta))
    print(f'Calibración de ejemplo: cd={c.cd:.5f}; ca={c.ca:.5f}')
    print('4/4 tags virtuales; sin ROS ni movimiento. Comandos de ejemplo, no calibración de una tanda.')

def ros():
    import rclpy
    from rclpy.node import Node
    from rclpy.executors import SingleThreadedExecutor
    from rclpy.qos import qos_profile_sensor_data
    from geometry_msgs.msg import PoseStamped
    from sensor_msgs.msg import Image
    from math import isfinite
    from time import monotonic
    IMAGEN='/granprix/sim/camera_tags/image_raw'
    class Render(Node):
        def __init__(self):
            super().__init__('granprix_render_tags_virtuales')
            self.pub=self.create_publisher(Image,IMAGEN,5)
            self.sub=self.create_subscription(PoseStamped,'/sim/pose',self.cb,qos_profile_sensor_data)
            self.ultimo=-1e9
        def cb(self,m):
            ahora=monotonic()
            if ahora-self.ultimo<.10: return
            self.ultimo=ahora
            if m.header.frame_id!='map': return
            p,q=m.pose.position,m.pose.orientation
            v=(p.x,p.y,q.x,q.y,q.z,q.w)
            if not all(isfinite(x) for x in v) or abs(sum(x*x for x in v[2:])-1)>.01: return
            yaw=atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
            im=renderizar(desde_arena(Pose(p.x,p.y,yaw)))
            msg=Image(); msg.header.stamp=m.header.stamp; msg.header.frame_id='granprix_camara_virtual_optica'
            msg.height=ALTO; msg.width=ANCHO; msg.encoding='bgr8'; msg.step=ANCHO*3; msg.data=array('B',im.tobytes())
            self.pub.publish(msg)
    class Detector(Node):
        def __init__(self):
            super().__init__('granprix_detector_tags_virtuales')
            self.pubs={n:self.create_publisher(PoseStamped,f'/granprix/sim/tag_pose/e{n}',5) for n in DOCKS}
            self.sub=self.create_subscription(Image,IMAGEN,self.cb,qos_profile_sensor_data)
            self.ultimo=-1e9
        def cb(self,m):
            if (m.header.frame_id!='granprix_camara_virtual_optica' or m.encoding!='bgr8' or m.height!=ALTO or m.width!=ANCHO or m.step!=ANCHO*3 or len(m.data)!=ALTO*ANCHO*3): return
            im=np.frombuffer(m.data,dtype=np.uint8).reshape(ALTO,ANCHO,3)
            for n,p,e in medir(im):
                msg=PoseStamped(); msg.header.stamp=m.header.stamp; msg.header.frame_id=MARCO
                msg.pose.position.x=p.x; msg.pose.position.y=p.y
                msg.pose.orientation.z=sin(p.theta/2); msg.pose.orientation.w=cos(p.theta/2)
                self.pubs[n].publish(msg)
                if monotonic()-self.ultimo>=1:
                    self.ultimo=monotonic(); self.get_logger().info(f'E{n} detectado: x={p.x:.3f} y={p.y:.3f} yaw={degrees(p.theta):.2f} error_px={e:.3f}')
    rclpy.init(); ex=SingleThreadedExecutor(); nodos=[]
    try:
        for C in (Render,Detector):
            nodo=C(); nodos.append(nodo); ex.add_node(nodo)
        print('AprilTags virtuales: SOLO LECTURA, arena_rc1; sin hardware.',flush=True)
        ex.spin()
    except KeyboardInterrupt: pass
    finally:
        ex.shutdown()
        for n in nodos: n.destroy_node()
        if rclpy.ok(): rclpy.shutdown()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True); g.add_argument('--demo',action='store_true'); g.add_argument('--simulacion',action='store_true')
    p.add_argument('--salida',default='evidencias/tags_virtuales_01')
    a=p.parse_args(); demo(a.salida) if a.demo else ros()

if __name__=='__main__': main()
