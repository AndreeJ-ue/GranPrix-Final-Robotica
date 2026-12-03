"""Laboratorio ROS 2 con AprilTags virtuales. Exclusivamente simulación.
No se suscribe a /sim/pose. No publica TF ni controla brazos físicos.
"""
import argparse
import csv
from dataclasses import dataclass
from math import atan2, cos, sin, hypot, pi, degrees, isfinite
from pathlib import Path
from .navegacion import Pose, DOCKS, normalizar_angulo as wrap, error_acople
from .calibracion import Calibrador
from .reset_pose import calcular_reset, pose_global
from .vuelta_ros import sat
from estacion.estrategia import EstrategiaDeCambio, ROLES, PoseDock
from estacion.brazo_simulado import BrazoSimulado

@dataclass(frozen=True)
class Mando:
    v: float = 0.
    w: float = 0.
    lateral: float = 0.

@dataclass(frozen=True)
class Medida:
    dock: int
    pose: Pose
    t: float  # captura convertida a reloj monotónico local
    odom: Pose  # odometría sincronizada con captura

class TandaVision:
    def __init__(self, vueltas=1, estabilizar=False, recalibrar=False, guiado=False):
        if type(vueltas) is not int or not 1 <= vueltas <= 4: raise ValueError('Vueltas inválidas')
        self.estabilizar=estabilizar; self.yaw_imu=None; self.objetivo=vueltas; self.vueltas=0; self.paradas=0; self.dock=1; self.pieza=None
        self.estado='LISTO'; self.motivo=''; self.ultimo=None; self.inicio=None
        self.fase_t=None; self.pit_t=None; self.tramo_t=None; self.transformacion=None
        self.cal=Calibrador(); self.anterior=Mando(); self.dist_cmd=self.giro_cmd=0.
        self.recalibrar=bool(recalibrar and estabilizar)
        self.guiado=bool(guiado and estabilizar); self.guia=None; self.diagnostico={}; self.fase_fallo=None; self.desvios=[]
        if self.recalibrar:
            self.cal=Calibrador(alpha=.20,paso_max=.01)
        self.hist_cmd=[]; self.muestra_cal=None; self.reg_cal=[]
        self.ancla_aprox=None; self.perdida_aprox=None; self.origen=None; self.rumbo=None; self.filas=[]; self.eventos=[]; self.ultimo_tag=None
        self.brazos={n:BrazoSimulado(almacen=[salida]*vueltas if salida else []) for n,(_,salida) in ROLES.items()}
        self.estaciones={n:EstrategiaDeCambio(n,b) for n,b in self.brazos.items()}

    def cambiar(self,s,t):
        self.estado=s; self.fase_t=t; self.eventos.append((t,s,self.dock,self.pieza)); return Mando()
    def falla(self,m,t):
        if self.estado not in ('FIN','FALLA'):
            self.motivo=m; self.fase_fallo=self.estado
            if self.pit_t is not None and self.estado!='LISTO':
                if getattr(self,'fila_actual',None) is not None:
                    self.fila_actual.update(t_pit=t-self.pit_t,ok=False)
                else:
                    antes=getattr(self,'antes',None)
                    self.filas.append(dict(vuelta=self.vueltas+1,dock=self.dock,antes_cm=100*antes[0] if antes else '',antes_deg=degrees(antes[1]) if antes else '',despues_cm='',despues_deg='',reintentos=getattr(self,'reintentos',0),cd=self.cal.cd,ca=self.cal.ca,t_acople='',operacion='fallo',t_pit=t-self.pit_t,ok=False))
            self.cambiar('FALLA',t)
        self.anterior=Mando(); return Mando()
    def fresca(self,t,m):
        return (isinstance(m,Medida) and m.dock==self.dock and isinstance(m.pose,Pose)
                and isinstance(m.odom,Pose) and isfinite(m.t) and 0<=t-m.t<=.30)
    def errores(self,p):
        dx,dy,a=error_acople(p,self.dock); return hypot(dx,dy),abs(a)
    def salida(self,m):
        self.anterior=m; return m
    def nuevo_pit(self,t):
        self.pit_t=t; self.antes=None; self.reintentos=0; self.intento_t=None
        self.verificar_t=None; self.ultimo_tag=None; self.ultimo_intento=None; self.fila_actual=None
        return self.cambiar('MEDIR',t)
    def preparar(self,t,p):
        self.yaw_imu=p.theta; self.guia=p if self.guiado else None; self.origen=p; self.dock=self.dock%4+1; self.pit_t=None; self.tramo_t=t
        d=DOCKS[self.dock]; self.rumbo=atan2(d.y-p.y,d.x-p.x)
        self.giro_obj=wrap(self.rumbo-p.theta); self.dist_obj=hypot(d.x-p.x,d.y-p.y)
        self.ancla_aprox=None; self.perdida_aprox=None
        self.giro_meta=self.cal.giro_comandado(self.giro_obj); self.dist_meta=self.cal.distancia_comandada(self.dist_obj)
        self.dist_cmd=self.giro_cmd=0.; self.alineacion_meta=None
        self.hist_cmd=[(t,0.,0.)]; self.muestra_cal=None
        return self.cambiar('GIRANDO',t)
    def mando_aprox(self,p,limite):
        d=DOCKS[self.dock]; dx=d.x-p.x; dy=d.y-p.y; c,s=cos(p.theta),sin(p.theta)
        vx=1.5*(c*dx+s*dy); vy=1.5*(-s*dx+c*dy); mag=hypot(vx,vy); k=min(1.,limite/mag) if mag else 1.
        return Mando(vx*k,sat(2*wrap(d.theta-p.theta),.4),vy*k)

    def capturar_cal(self,m):
        """Congela la primera observación antes de la aproximación visual.
        Las integrales se interpolan al instante de captura, no al de recepción.
        No se reutilizan muestras ni se incluyen correcciones laterales del pit.
        """
        if not self.recalibrar or self.muestra_cal is not None or self.origen is None:
            return
        fila=dict(vuelta=self.vueltas+1,dock=self.dock,t=m.t,dist_cmd='',dist_med='',giro_cmd='',giro_med='',muestra_cd='',muestra_ca='',acepta_cd=False,acepta_ca=False,motivo='sin intervalo de comandos')
        self.muestra_cal=fila
        for a,b in zip(self.hist_cmd,self.hist_cmd[1:]):
            if a[0]<=m.t<=b[0] and b[0]>a[0]:
                k=(m.t-a[0])/(b[0]-a[0]); dc=a[1]+k*(b[1]-a[1]); gc=a[2]+k*(b[2]-a[2]); break
        else: return
        dx=m.pose.x-self.origen.x; dy=m.pose.y-self.origen.y
        dm=dx*cos(self.rumbo)+dy*sin(self.rumbo)
        lateral=-dx*sin(self.rumbo)+dy*cos(self.rumbo)
        gm=wrap(m.pose.theta-self.origen.theta)
        fila.update(dist_cmd=dc,dist_med=dm,giro_cmd=gc,giro_med=gm,motivo='')
        if dc>=.8 and abs(lateral)<=.25 and abs(wrap(m.pose.theta-self.rumbo))<=pi/9:
            fila['muestra_cd']=dm/dc
        if .5<=abs(gc)<=2.5 and abs(gm)<=2.8 and abs(wrap(m.pose.theta-self.rumbo))<=pi/9:
            fila['muestra_ca']=gm/gc

    def aplicar_cal(self):
        """Aprende solo al verificar el acople; conserva límites conservadores."""
        if not self.recalibrar or self.muestra_cal is None: return
        f=self.muestra_cal; self.muestra_cal=None
        f.update(cd_anterior=self.cal.cd,ca_anterior=self.cal.ca)
        for escala in ('cd','ca'):
            r=f['muestra_'+escala]
            if isinstance(r,(int,float)) and isfinite(r) and .85<=r<=1.15:
                viejo=getattr(self.cal,escala)
                nuevo=max(.90,min(1.10,viejo+sat(self.cal.alpha*(r-viejo),self.cal.paso_max)))
                setattr(self.cal,escala,nuevo); f['acepta_'+escala]=True
        if not f['acepta_cd'] and not f['acepta_ca'] and not f['motivo']:
            f['motivo']='muestras fuera de umbral o movimiento insuficiente'
        f.update(cd=self.cal.cd,ca=self.cal.ca); self.reg_cal.append(f)

    def actualizar_guia(self,dt,velocidad,giro):
        # Twist corporal publicado por /odom; la posición de /odom no se usa
        # para integrar esta guía. No es ground truth de posición.
        if self.guia is None: return
        vx,vy=velocidad
        a=wrap(self.yaw_imu-giro*dt/2.)
        p=self.guia
        self.guia=Pose(p.x+dt*(vx*cos(a)-vy*sin(a)),p.y+dt*(vx*sin(a)+vy*cos(a)),self.yaw_imu)

    def mando_recta(self):
        p=self.guia; d=DOCKS[self.dock]; a=self.rumbo
        dx,dy=d.x-p.x,d.y-p.y
        avance=dx*cos(a)+dy*sin(a); lateral=-dx*sin(a)+dy*cos(a)
        # Control proporcional transversal y avance; la norma total no supera 0.10.
        # El aprendizaje es feed-forward, no reemplaza la realimentación.
        cd=self.cal.cd if self.recalibrar else 1.
        vx=sat(1.6*avance/cd,.10); vy=sat(2.*lateral/cd,.065)
        # En recta no retroceder salvo en aproximación final bajo visión.
        vx=max(0.,vx)
        delta=wrap(a-self.yaw_imu); c,s=cos(delta),sin(delta)
        mag=hypot(vx,vy); k=min(1.,.10/mag) if mag else 1.
        ca=self.cal.ca if self.recalibrar else 1.
        return Mando(k*(c*vx-s*vy),sat(3*delta/ca,.35),k*(s*vx+c*vy))

    def paso(self,t,odom,medida=None,detenido=True,seguro=True,giro_imu=None,velocidad=None):
        if self.estado in ('FIN','FALLA'): return Mando()
        if not isfinite(t):
            return self.falla('Reloj o intervalo inválido: tiempo no finito',self.ultimo if self.ultimo is not None else 0.)
        dt=0. if self.ultimo is None else t-self.ultimo
        # El primer callback ROS puede demorarse por el arranque de DDS/logging.
        # Solo toleramos ese retraso en la primera medición, antes de movernos.
        # No se integra ese intervalo y no se reinician los plazos del pit.
        arranque_quieto=(self.estabilizar and self.estado=='MEDIR' and self.dock==1
                         and self.paradas==0 and self.vueltas==0 and self.origen is None
                         and self.anterior==Mando() and detenido and seguro
                         and isinstance(odom,Pose) and self.pit_t is not None)
        if dt<0 or (dt>.25 and not arranque_quieto):
            return self.falla(f'Reloj o intervalo inválido: dt={dt:.6f} s',self.ultimo if self.ultimo is not None else t)
        if arranque_quieto and dt>.25:
            if t-self.pit_t>=1.:
                return self.falla(f'Arranque sin medición o ciclo a tiempo: dt={dt:.6f} s',t)
            dt=0.
        self.ultimo=t
        if not seguro or not isinstance(odom,Pose): return self.falla('Sensores o seguridad',t)
        if self.estado=='LISTO':
            if not detenido: return self.falla('Inicio en movimiento',t)
            self.inicio=t; return self.salida(self.nuevo_pit(t))
        if t-self.inicio>=720: return self.falla('Tanda agotó 12 min',t)
        if self.pit_t is not None and t-self.pit_t>=10: return self.falla('Pit agotó 10 s',t)
        if self.tramo_t is not None and self.pit_t is None and t-self.tramo_t>=45: return self.falla('Tramo agotó 45 s',t)
        # Integrales de las órdenes realmente mantenidas desde el ciclo anterior.
        if self.estado in ('GIRANDO','AVANZANDO','ALINEANDO'):
            if self.guiado and self.yaw_imu is not None and self.estado=='AVANZANDO':
                delta=wrap(self.yaw_imu-self.rumbo)
                self.dist_cmd+=(self.anterior.v*cos(delta)-self.anterior.lateral*sin(delta))*dt
            else:
                self.dist_cmd+=self.anterior.v*dt
            self.giro_cmd+=self.anterior.w*dt
        if self.estabilizar and self.yaw_imu is not None:
            if giro_imu is None or not isfinite(giro_imu): return self.falla('IMU no disponible',t)
            self.yaw_imu=wrap(self.yaw_imu+giro_imu*dt)
        if self.guiado and self.guia is not None:
            if not isinstance(velocidad,(tuple,list)) or len(velocidad)!=2 or not all(isfinite(x) for x in velocidad):
                return self.falla('Velocidad corporal no disponible',t)
            self.actualizar_guia(dt,velocidad,giro_imu)
        if self.guiado and self.fresca(t,medida):
            q=medida.pose
            if not (-.01<=q.x<=2.81 and -.01<=q.y<=2.81): return self.falla('Medición visual fuera de zona',t)
        if self.transformacion is not None:
            if self.guiado and self.guia is not None:
                p=self.guia
            else:
                p=pose_global(self.transformacion,odom)
            if not (-.01<=p.x<=2.81 and -.01<=p.y<=2.81): return self.falla('Fuera de zona estimada',t)
        if self.recalibrar and self.origen is not None and self.muestra_cal is None and self.estado in ('GIRANDO','AVANZANDO','ALINEANDO','MEDIR'):
            if not self.hist_cmd or t>self.hist_cmd[-1][0]: self.hist_cmd.append((t,self.dist_cmd,self.giro_cmd))
        # Plazo absoluto, incluso cuando siguen llegando imágenes válidas.
        if self.estado=='APROXIMANDO' and t-self.fase_t>=8:
            return self.falla('Aproximación visual agotada',t)
        if self.estabilizar and self.estado in ('AVANZANDO','ALINEANDO','APROXIMANDO') and self.fresca(t,medida):
            e,a=self.errores(medida.pose)
            if e<=.45 and a<=pi/3:
                if self.estado!='APROXIMANDO':
                    self.capturar_cal(medida)
                    self.cambiar('APROXIMANDO',t)
                # Ancla de visión reciente para pérdidas breves antes del pit.
                self.ancla_aprox=medida; self.perdida_aprox=None
                if e<=.12 and a<=pi/12: return self.salida(self.nuevo_pit(t))
                return self.salida(self.mando_aprox(medida.pose,.08))
        if self.estado=='APROXIMANDO':
            # No buscar a ciegas si nunca hubo visión válida ni usar ground truth.
            # Proyectar la última observación con odometría durante una pérdida
            # corta y limitada. Nunca autoriza acople o intercambio sin visión.
            ancla=getattr(self,'ancla_aprox',None)
            if self.perdida_aprox is None: self.perdida_aprox=t
            if ancla is not None and t-self.perdida_aprox<2. and t-ancla.t<2.3:
                p=pose_global(calcular_reset(ancla.pose,ancla.odom),odom)
                e,a=self.errores(p)
                recorrido=hypot(p.x-ancla.pose.x,p.y-ancla.pose.y)
                if recorrido<.10 and .18<e<=.45 and a<=pi/9 and .14<=p.x<=2.66 and .14<=p.y<=2.66:
                    return self.salida(self.mando_aprox(p,.045))
            return self.salida(Mando())
        if self.estado=='GIRANDO':
            rem=wrap(self.rumbo-self.yaw_imu) if self.estabilizar else self.giro_meta-self.giro_cmd
            if abs(rem)<=(.015 if self.estabilizar else .002): return self.salida(self.cambiar('AVANZANDO',t))
            return self.salida(Mando(w=sat(rem/max(dt,.05)/(self.cal.ca if self.recalibrar else 1.),.5)))
        if self.estado=='AVANZANDO':
            if self.guiado and self.guia is not None:
                d=DOCKS[self.dock]; dx=d.x-self.guia.x; dy=d.y-self.guia.y
                rem=dx*cos(self.rumbo)+dy*sin(self.rumbo)
                lateral=-dx*sin(self.rumbo)+dy*cos(self.rumbo)
                self.desvios.append(dict(t=t-self.inicio,vuelta=self.vueltas+1,dock=self.dock,desvio_cm=100*abs(lateral),restante_m=rem))
                if rem<=.035 and abs(lateral)<=.035:
                    return self.salida(self.cambiar('ALINEANDO',t))
                return self.salida(self.mando_recta())
            rem=self.dist_meta-self.dist_cmd
            if rem<=.001:
                # Alineación nominal adicional; se incluye en la integral angular.
                self.alineacion_meta=self.giro_cmd+self.cal.giro_comandado(wrap(DOCKS[self.dock].theta-self.rumbo))
                return self.salida(self.cambiar('ALINEANDO',t))
            return self.salida(Mando(v=min(.10,rem/max(dt,.05)),w=sat(3*wrap(self.rumbo-self.yaw_imu)/(self.cal.ca if self.recalibrar else 1.),.35) if self.estabilizar else 0.))
        if self.estado=='ALINEANDO':
            rem=wrap(DOCKS[self.dock].theta-self.yaw_imu) if self.estabilizar else self.alineacion_meta-self.giro_cmd
            if abs(rem)<=(.015 if self.estabilizar else .002): return self.salida(self.nuevo_pit(t))
            return self.salida(Mando(w=sat(rem/max(dt,.05)/(self.cal.ca if self.recalibrar else 1.),.5)))
        # En el pit se exige visión reciente y, al medir, chasis detenido.
        if not self.fresca(t,medida):
            if self.estado in ('CORRIGIENDO','VERIFICANDO','INTERCAMBIO'): return self.falla('Tag perdido o antiguo',t)
            if t-self.pit_t>=1.: return self.falla('No llegó medición del tag esperado',t)
            return self.salida(Mando())
        p=medida.pose; e,a=self.errores(p)
        if self.estado=='MEDIR':
            if not detenido or medida.t<self.fase_t: return self.salida(Mando())
            if e>.22 or a>pi/3: return self.falla('Fuera de zona de acople',t)
            self.antes=(e,a); self.ultimo_tag=medida.t
            self.capturar_cal(medida)
            if self.origen is not None and not self.estabilizar:
                # Cuerda proyectada sobre el rumbo comandado, antes de corregir.
                recorrido=(p.x-self.origen.x)*cos(self.rumbo)+(p.y-self.origen.y)*sin(self.rumbo)
                self.cal.actualizar_distancia(self.dist_cmd,recorrido)
                self.cal.actualizar_giro(self.giro_cmd,wrap(p.theta-self.origen.theta))
            self.transformacion=calcular_reset(p,medida.odom)
            if self.guiado: self.guia=p; self.yaw_imu=p.theta
            return self.salida(self.cambiar('CORRIGIENDO',t))
        if self.estado in ('CORRIGIENDO','VERIFICANDO','REMEDIR'):
            if t-self.pit_t>=4.8: return self.falla('Presupuesto de acople agotado',t)
            if e>.22 or a>pi/3: return self.falla('Fuera de zona de acople',t)
            # Margen frente a ruido de visión, más estricto que la regla oficial.
            if e<=.030 and a<=pi/36:
                if self.estado!='VERIFICANDO':
                    self.verificar_t=t; return self.salida(self.cambiar('VERIFICANDO',t))
                if not detenido or t-self.verificar_t<.20 or medida.t<=self.verificar_t: return self.salida(Mando())
                self.transformacion=calcular_reset(p,medida.odom)
                self.aplicar_cal()
                self.filas.append({'vuelta':self.vueltas+1,'dock':self.dock,'antes_cm':100*self.antes[0],'antes_deg':degrees(self.antes[1]),'despues_cm':100*e,'despues_deg':degrees(a),'reintentos':self.reintentos,'cd':self.cal.cd,'ca':self.cal.ca,'t_acople':t-self.pit_t,'operacion':'retorno' if self.dock==1 and self.paradas==4*(self.vueltas+1) and self.vueltas+1==self.objetivo else 'intercambio','t_pit':'','ok':False})
                self.fila_actual=self.filas[-1]
                if self.dock==1 and self.paradas==4*(self.vueltas+1):
                    if self.pieza is not None: return self.falla('Retorno con pieza',t)
                    self.vueltas+=1; self.eventos.append((t,'VUELTA_OK',self.dock,self.pieza))
                    if self.vueltas==self.objetivo:
                        self.filas[-1].update(t_pit=t-self.pit_t,ok=True)
                        return self.salida(self.cambiar('FIN',t))
                    self.filas[-1]['vuelta']=self.vueltas+1
                dx,dy,yaw=error_acople(p,self.dock); b=self.brazos[self.dock]; b.cuna=self.pieza
                self.resultado=self.estaciones[self.dock].cambiar(PoseDock(dx,dy,degrees(yaw)),self.pieza)
                if not self.resultado.ok: return self.falla(self.resultado.error,t)
                return self.salida(self.cambiar('INTERCAMBIO',t))
            if self.estado=='VERIFICANDO': self.verificar_t=None
            if self.estado=='REMEDIR':
                if not detenido or medida.t<=self.fase_t: return self.salida(Mando())
                self.intento_t=None
            if self.intento_t is not None and t-self.intento_t>=2.0:
                if self.reintentos>=2: return self.falla('Dos reintentos agotados',t)
                return self.salida(self.cambiar('REMEDIR',t))
            if self.intento_t is None:
                if self.reintentos>=2: return self.falla('Dos reintentos agotados',t)
                self.reintentos+=1; self.intento_t=t
            if self.estado!='CORRIGIENDO': self.cambiar('CORRIGIENDO',t)
            d=DOCKS[self.dock]; dx=d.x-p.x; dy=d.y-p.y; c,s=cos(p.theta),sin(p.theta)
            vx=2.5*(c*dx+s*dy); vy=2.5*(-s*dx+c*dy); mag=hypot(vx,vy)
            k=min(1.,.10/mag) if mag else 1.
            return self.salida(Mando(vx*k,sat(3*wrap(d.theta-p.theta),.5),vy*k))
        if self.estado=='INTERCAMBIO':
            if not detenido or e>.04 or a>pi/30: return self.falla('Pose o movimiento durante intercambio',t)
            if t-self.fase_t>=self.resultado.t_cambio:
                self.transformacion=calcular_reset(p,medida.odom)
                self.pieza=self.resultado.pieza_dejo; self.paradas+=1
                self.filas[-1].update(t_pit=t-self.pit_t,ok=True)
                self.eventos.append((t,'INTERCAMBIO_OK',self.dock,self.pieza))
                return self.salida(self.preparar(t,p))
            return self.salida(Mando())
        return self.falla('Estado desconocido',t)

CAMPOS=['vuelta','dock','antes_cm','antes_deg','despues_cm','despues_deg','reintentos','cd','ca','t_acople','operacion','t_pit','ok']

def guardar(ruta,v):
    with (ruta/'pits_vision.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=CAMPOS); w.writeheader(); w.writerows(v.filas)
    if v.guiado:
        with (ruta/'trayectoria_guiada.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=['t','vuelta','dock','desvio_cm','restante_m']); w.writeheader(); w.writerows(v.desvios)
    if v.recalibrar:
        campos=['vuelta','dock','t','dist_cmd','dist_med','giro_cmd','giro_med','muestra_cd','muestra_ca','acepta_cd','acepta_ca','motivo','cd_anterior','ca_anterior','cd','ca']
        with (ruta/'calibracion_vision.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=campos); w.writeheader(); w.writerows(v.reg_cal)
    import json
    (ruta/'resumen.json').write_text(json.dumps(dict(origen='ROS 2 simulación; medición AprilTag virtual; intercambio lógico',estado=v.estado,motivo=v.motivo,vueltas=v.vueltas,intercambios=v.paradas,cd=v.cal.cd,ca=v.cal.ca,recalibrar=v.recalibrar,muestras_calibracion=len(v.reg_cal),guiado=v.guiado,fase_fallo=v.fase_fallo,diagnostico=v.diagnostico),indent=2),encoding='utf-8')

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--simulacion',action='store_true',required=True); p.add_argument('--vueltas',type=int,choices=range(1,5),default=1); p.add_argument('--salida',required=True)
    p.add_argument('--recalibrar',action='store_true',help='Aprendizaje experimental con IMU y visión')
    p.add_argument('--guiado',action='store_true',help='Corrección transversal con twist e IMU, exclusiva del simulador')
    args=p.parse_args()
    import time
    from collections import deque
    import rclpy
    from rclpy.node import Node
    from rclpy.qos import qos_profile_sensor_data
    from rclpy.signals import SignalHandlerOptions
    from geometry_msgs.msg import Twist,PoseStamped
    from nav_msgs.msg import Odometry
    from sensor_msgs.msg import Imu
    from std_msgs.msg import Bool
    ruta=Path(args.salida); ruta.mkdir(parents=True,exist_ok=False)
    def pose(m):
        p,q=m.position,m.orientation
        if not all(isfinite(x) for x in (p.x,p.y,q.x,q.y,q.z,q.w)) or abs(q.x*q.x+q.y*q.y+q.z*q.z+q.w*q.w-1)>.01: raise ValueError('Pose inválida')
        return Pose(p.x,p.y,atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z)))
    def stamp(m): return m.header.stamp.sec+m.header.stamp.nanosec*1e-9
    class Nodo(Node):
        def __init__(self):
            super().__init__('granprix_tanda_vision'); self.v=TandaVision(args.vueltas,estabilizar=True,recalibrar=args.recalibrar,guiado=args.guiado); self.pub=self.create_publisher(Twist,'/cmd_vel',10)
            self.it=None; self.gz=None; self.velocidad=None
            self.create_subscription(Imu,'/imu/data_raw',self.imu_cb,qos_profile_sensor_data)
            self.create_subscription(Odometry,'/odom',self.odom_cb,qos_profile_sensor_data)
            self.create_subscription(Bool,'/sim/collision',self.col_cb,qos_profile_sensor_data)
            self.subs=[self.create_subscription(PoseStamped,f'/granprix/sim/tag_pose/e{n}',lambda m,n=n:self.tag_cb(m,n),qos_profile_sensor_data) for n in DOCKS]
            self.hist=deque(maxlen=200); self.tags={}; self.odom=None; self.ot=self.ct=None; self.col=False; self.detenido=False
            self.inicio=time.monotonic(); self.activo=False; self.fin=None; self.indice=0; self.filas=0
            self.create_timer(.05,self.tick)
        def imu_cb(self,m):
            self.gz=m.angular_velocity.z; self.it=time.monotonic() if isfinite(self.gz) else None
        def odom_cb(self,m):
            try:
                if m.header.frame_id!='odom': raise ValueError('Marco odom incorrecto')
                o=pose(m.pose.pose); vel=m.twist.twist; vals=(vel.linear.x,vel.linear.y,vel.angular.z)
                if not all(isfinite(x) for x in vals): raise ValueError('Velocidad inválida')
            except ValueError: self.odom=None; self.ot=None; return
            self.velocidad=vals[:2]; self.odom=o; self.ot=time.monotonic(); self.hist.append((stamp(m),o)); self.detenido=hypot(*vals[:2])<.005 and abs(vals[2])<.02
        def tag_cb(self,m,n):
            try:
                if m.header.frame_id!='granprix_circuito': return
                q=pose(m.pose); st=stamp(m); edad=self.get_clock().now().nanoseconds*1e-9-st
                if not 0<=edad<=.30 or not self.hist: return
                ts,o=min(self.hist,key=lambda h:abs(h[0]-st))
                if abs(ts-st)>.06: return
                viejo=self.tags.get(n)
                if viejo is not None and st<=viejo[0]: return
                self.tags[n]=(st,Medida(n,q,time.monotonic()-edad,o))
            except ValueError: return
        def col_cb(self,m):
            self.ct=time.monotonic(); self.col=m.data
            if self.col and self.activo: self.v.falla('Colisión',self.ct); self.pub.publish(Twist())
        def tick(self):
            t=time.monotonic(); publicadores=self.count_publishers('/cmd_vel'); exclusivo=publicadores==1
            edades={k:None if x is None else t-x for k,x in (('odom',self.ot),('colision',self.ct),('imu',self.it))}
            problemas=[]
            if not exclusivo: problemas.append(f'/cmd_vel: {publicadores} publicadores (se exige 1)')
            if self.col: problemas.append('colisión detectada')
            for k,e in edades.items():
                if e is None or not 0<=e<=.5: problemas.append(f'{k}: sin datos recientes ({e})')
            seguro=not problemas
            if not self.activo:
                if seguro and self.detenido and self.tags.get(1) and self.v.fresca(t,self.tags[1][1]): self.activo=True
                elif t-self.inicio<8: return
                else: self.v.falla('Inicio sin tag E1, sensores o mando exclusivo',t)
            if self.activo and not seguro and self.v.estado not in ('FIN','FALLA'):
                self.v.diagnostico=dict(edades_s=edades,publicadores_cmd_vel=publicadores,colision=self.col)
                self.v.falla('Sensores o seguridad: '+'; '.join(problemas),t)
            m=self.v.paso(t,self.odom,self.tags.get(self.v.dock,(None,None))[1],self.detenido,seguro,self.gz,self.velocidad)
            if self.activo or exclusivo:
                cmd=Twist(); cmd.linear.x=m.v; cmd.linear.y=m.lateral; cmd.angular.z=m.w; self.pub.publish(cmd)
            for _,e,n,p in self.v.eventos[self.indice:]: self.get_logger().info(f'E{n} {e}; pieza={p or "vacío"}')
            self.indice=len(self.v.eventos)
            for f in self.v.filas[self.filas:]:
                antes=f"{f['antes_cm']:.2f} cm" if f['antes_cm']!='' else 'sin medición'
                despues=f"{f['despues_cm']:.2f} cm" if f['despues_cm']!='' else 'sin medición'
                self.get_logger().info(f"E{f['dock']} antes={antes}; después={despues}; cd={f['cd']:.5f}; ca={f['ca']:.5f}; reintentos={f['reintentos']}")
            self.filas=len(self.v.filas)
            if self.v.estado in ('FIN','FALLA') and self.fin is None:
                self.fin=t; self.get_logger().info(f'{self.v.estado}: {self.v.vueltas}/{self.v.objetivo} vueltas; {self.v.paradas}/{4*self.v.objetivo} intercambios; {self.v.motivo}')
    rclpy.init(args=[],signal_handler_options=SignalHandlerOptions.NO); nodo=None
    try:
        nodo=Nodo()
        while rclpy.ok() and (nodo.fin is None or time.monotonic()-nodo.fin<.5): rclpy.spin_once(nodo,timeout_sec=.1)
    except KeyboardInterrupt:
        if nodo: nodo.v.falla('Cancelación por operador',time.monotonic())
    finally:
        if nodo:
            try:
                if rclpy.ok() and nodo.activo:
                    for _ in range(3): nodo.pub.publish(Twist()); time.sleep(.05)
            finally:
                guardar(ruta,nodo.v); nodo.destroy_node()
        if rclpy.ok(): rclpy.shutdown()

if __name__=='__main__': main()
