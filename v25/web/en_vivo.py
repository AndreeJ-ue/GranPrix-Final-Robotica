"""Monitor de solo lectura para Yahboom simulado. No publica comandos ROS.
Ejecutar con ROS 2 Humble cargado y el entorno .venv activo.
"""
import argparse
import csv
import json
import math
from pathlib import Path
from threading import RLock, Thread
from time import monotonic, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

CAMPOS = 't,x,y,theta,v,w,ax,ay,az,gx,gy,gz,bateria'.split(',')

class Datos:
    def __init__(self, reloj=monotonic):
        self.reloj = reloj
        self.lock = RLock()
        self.muestras = {}
        self.trayectoria = []
        self.filas = 0

    def actualizar(self, nombre, valor):
        with self.lock:
            self.muestras[nombre] = (self.reloj(), valor)
            if nombre == 'odom':
                p = [valor['x'], valor['y']]
                if not self.trayectoria or math.hypot(p[0]-self.trayectoria[-1][0], p[1]-self.trayectoria[-1][1]) >= .015:
                    self.trayectoria.append(p)
                    self.trayectoria = self.trayectoria[-4096:]

    def reciente(self, nombre, max_edad=1.0):
        with self.lock:
            item = self.muestras.get(nombre)
            return item[1] if item is not None and 0 <= self.reloj()-item[0] <= max_edad else None

    def estado(self):
        with self.lock:
            return {**{n:self.reciente(n) for n in ('odom','imu','voltaje','real','colision')},
                    'camara': self.reciente('jpeg') is not None,
                    'trayectoria': list(self.trayectoria), 'filas': self.filas}

    def fila(self, t):
        with self.lock:
            odom, imu, v = (self.reciente(n) for n in ('odom','imu','voltaje'))
            if odom is None or imu is None or v is None:
                return None
            return [t, *[odom[k] for k in ('x','y','theta','v','w')],
                    *[imu[k] for k in ('ax','ay','az','gx','gy','gz')], v]


def yaw(q):
    x,y,z,w = q
    n = math.sqrt(x*x+y*y+z*z+w*w)
    if not math.isfinite(n) or n < 1e-9:
        raise ValueError('cuaternión inválido')
    x,y,z,w = (a/n for a in q)
    return math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))


def jpeg_imagen(data, alto, ancho, paso, encoding):
    import cv2
    import numpy as np
    canales = {'rgb8':3,'bgr8':3,'mono8':1}.get(encoding)
    if canales is None or min(alto,ancho)<=0 or paso<ancho*canales or len(data)!=alto*paso:
        raise ValueError('imagen inválida o formato no admitido')
    img = np.frombuffer(bytes(data), dtype=np.uint8).reshape(alto,paso)[:,:ancho*canales]
    img = img.reshape(alto,ancho,canales)
    if encoding=='rgb8': img=cv2.cvtColor(img,cv2.COLOR_RGB2BGR)
    if encoding=='mono8': img=img[:,:,0]
    ok, buf=cv2.imencode('.jpg',img)
    if not ok: raise ValueError('no se pudo codificar JPEG')
    return buf.tobytes()


def servidor(datos, puerto=8081):
    html=Path(__file__).with_name('en_vivo.html').read_bytes()
    class Handler(BaseHTTPRequestHandler):
        def enviar(self,codigo,contenido,tipo):
            self.send_response(codigo); self.send_header('Content-Type',tipo)
            self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(contenido)))
            self.end_headers()
            try: self.wfile.write(contenido)
            except (BrokenPipeError,ConnectionResetError): pass
        def do_GET(self):
            ruta=urlsplit(self.path).path
            if ruta=='/': self.enviar(200,html,'text/html; charset=utf-8')
            elif ruta=='/api/telemetria': self.enviar(200,json.dumps(datos.estado(),allow_nan=False).encode(),'application/json')
            elif ruta=='/camara.jpg':
                img=datos.reciente('jpeg')
                self.enviar(200,img,'image/jpeg') if img is not None else self.enviar(503,b'Sin imagen reciente','text/plain')
            else: self.enviar(404,b'Ruta inexistente','text/plain')
        def log_message(self,*args): pass
    return ThreadingHTTPServer(('127.0.0.1',puerto),Handler)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--puerto',type=int,default=8081)
    p.add_argument('--salida',required=True,help='Carpeta nueva de registro')
    args=p.parse_args()
    import rclpy
    from rclpy.node import Node
    from rclpy.executors import ExternalShutdownException
    from rclpy.qos import qos_profile_sensor_data
    from nav_msgs.msg import Odometry
    from sensor_msgs.msg import Image, Imu
    from geometry_msgs.msg import PoseStamped
    from std_msgs.msg import Float32, Bool
    datos=Datos()
    salida=Path(args.salida)
    salida.mkdir(parents=True,exist_ok=False)
    (salida/'origen.json').write_text(json.dumps({'origen':'tópicos ROS 2 del simulador Yahboom; no evidencia oficial','reloj':'Unix local, no NTP verificado','frecuencia_objetivo_hz':10,'theta':'rad','v':'m/s, eje x local','w':'rad/s','bateria':'voltios','muestreo':'últimas muestras disponibles, no sincronizadas; se omiten filas si falta un dato reciente'},ensure_ascii=False,indent=2),encoding='utf-8')
    with (salida/'sensores.csv').open('x',newline='',encoding='utf-8') as f:
        writer=csv.writer(f); writer.writerow(CAMPOS); f.flush()
        class Monitor(Node):
            def __init__(self):
                super().__init__('granprix_monitor_sim')
                for tipo,topico,cb in [(Odometry,'/odom',self.odom),(Imu,'/imu/data_raw',self.imu),(Float32,'/voltage',self.voltaje),(PoseStamped,'/sim/pose',self.real),(Bool,'/sim/collision',self.col),(Image,'/camera/image_raw',self.imagen)]:
                    self.create_subscription(tipo,topico,cb,qos_profile_sensor_data)
                self.create_timer(.1,self.guardar)
            def valores(self,n,d):
                if all(math.isfinite(v) for v in d.values()): datos.actualizar(n,d)
            def pose(self,p):
                q=p.orientation
                return dict(x=p.position.x,y=p.position.y,theta=yaw((q.x,q.y,q.z,q.w)))
            def odom(self,m):
                try: self.valores('odom',dict(self.pose(m.pose.pose),v=m.twist.twist.linear.x,w=m.twist.twist.angular.z))
                except ValueError: pass
            def real(self,m):
                try: self.valores('real',self.pose(m.pose))
                except ValueError: pass
            def imu(self,m):
                a,g=m.linear_acceleration,m.angular_velocity
                self.valores('imu',dict(ax=a.x,ay=a.y,az=a.z,gx=g.x,gy=g.y,gz=g.z))
            def voltaje(self,m):
                if math.isfinite(m.data): datos.actualizar('voltaje',float(m.data))
            def col(self,m): datos.actualizar('colision',bool(m.data))
            def imagen(self,m):
                try: datos.actualizar('jpeg',jpeg_imagen(m.data,m.height,m.width,m.step,m.encoding))
                except (ValueError,RuntimeError) as e: self.get_logger().warn(str(e),throttle_duration_sec=5.0)
            def guardar(self):
                fila=datos.fila(time())
                if fila is not None:
                    writer.writerow(fila); f.flush()
                    with datos.lock: datos.filas+=1
        rclpy.init(args=[]); nodo=None; s=None; hilo=None
        try:
            nodo=Monitor(); s=servidor(datos,args.puerto)
            hilo=Thread(target=s.serve_forever,daemon=True); hilo.start()
            print(f'MONITOR ROS 2: http://localhost:{args.puerto}/ | solo lectura | {salida}/sensores.csv',flush=True)
            rclpy.spin(nodo)
        except KeyboardInterrupt: pass
        except ExternalShutdownException: pass
        finally:
            if hilo is not None: s.shutdown(); hilo.join()
            if s is not None: s.server_close()
            if nodo is not None: nodo.destroy_node()
            if rclpy.ok(): rclpy.shutdown()
            print(f'Filas guardadas: {datos.filas}',flush=True)

if __name__=='__main__': main()
