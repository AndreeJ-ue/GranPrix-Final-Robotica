"""Tanda de una a cuatro vueltas de laboratorio en ROS 2: odometría + estaciones lógicas.
NO usa AprilTag, MQTT ni guardián; NO usar con hardware conectado.
Arranque conocido: E1, mirando al sur, en arena_rc1 (1,1,-pi/2).
"""
from dataclasses import dataclass
from math import hypot, pi, degrees, isfinite, atan2, sin, cos
from .navegacion import Pose, DOCKS, planificar_tramo, normalizar_angulo, error_acople
from .reset_pose import calcular_reset, pose_global
from .calibracion import Calibrador
from estacion.estrategia import EstrategiaDeCambio, ROLES, PoseDock
from estacion.brazo_simulado import BrazoSimulado

@dataclass(frozen=True)
class Mando:
    v: float = 0.
    w: float = 0.

def sat(x, lim):
    return max(-lim, min(lim, x))

class Vuelta:
    """Control proporcional de pose odométrica, distinto del ejecutor temporal.
    Reloj monotónico. La pose inicial conocida sólo se usa una vez.
    """
    def __init__(self, vueltas_objetivo=1):
        if type(vueltas_objetivo) is not int or not 1 <= vueltas_objetivo <= 4:
            raise ValueError('Se requieren de 1 a 4 vueltas')
        self.vueltas_objetivo=vueltas_objetivo
        self.estado='LISTO'; self.dock=1; self.pieza=None
        self.paradas=0; self.vueltas=0; self.motivo=''; self.eventos=[]
        self.inicio=self.ultimo=self.fase_t=self.pit_t=None
        self.transformacion=None; self.resultado=None
        self.calibrador=Calibrador()  # neutro: no hay observación externa
        self.brazos={n:BrazoSimulado(almacen=[salida]*vueltas_objetivo if salida else []) for n,(_,salida) in ROLES.items()}
        self.estaciones={n:EstrategiaDeCambio(n,b) for n,b in self.brazos.items()}

    def cambiar(self, estado, t):
        self.estado=estado; self.fase_t=t
        self.eventos.append((t,estado,self.dock,self.pieza))
        return Mando()

    def fallar(self, motivo, t):
        if self.estado not in ('FIN','FALLA'):
            self.motivo=motivo; self.cambiar('FALLA',t)
        return Mando()

    def paso(self,t,odom,detenido=True,seguro=True):
        if self.estado in ('FIN','FALLA'): return Mando()
        if not isfinite(t) or (self.ultimo is not None and not 0<=t-self.ultimo<=.25):
            return self.fallar('Reloj o intervalo inválido',self.ultimo or 0.)
        self.ultimo=t
        if not seguro or not isinstance(odom,Pose): return self.fallar('Sensores o seguridad',t)
        if self.estado=='LISTO':
            if not detenido: return self.fallar('Inicio en movimiento',t)
            self.inicio=t; self.transformacion=calcular_reset(DOCKS[1],odom)
            self.pit_t=t
            return self.cambiar('VERIFICANDO',t)
        if t-self.inicio>=720: return self.fallar('Tiempo de tanda agotado',t)
        if self.pit_t is not None and t-self.pit_t>=10: return self.fallar('Pit agotó 10 s',t)
        if self.estado in ('GIRANDO','AVANZANDO','ALINEANDO') and t-self.tramo_t>=45:
            return self.fallar('Tramo agotó 45 s',t)
        p=pose_global(self.transformacion,odom)
        d=DOCKS[self.dock]; rho=hypot(d.x-p.x,d.y-p.y)
        yaw=normalizar_angulo(d.theta-p.theta)
        if not (-.01<=p.x<=2.81 and -.01<=p.y<=2.81):
            return self.fallar('Fuera de zona nominal según odometría',t)
        if self.estado=='GIRANDO':
            if rho<=.015: return self.cambiar('ALINEANDO',t)
            plan=planificar_tramo(p,self.dock,self.calibrador)
            if abs(plan.giro)<=.025: return self.cambiar('AVANZANDO',t)
            return Mando(w=sat(2*plan.giro,.5))
        if self.estado=='AVANZANDO':
            if rho<=.015: return self.cambiar('ALINEANDO',t)
            error=normalizar_angulo(atan2(d.y-p.y,d.x-p.x)-p.theta)
            if abs(error)>.35: return self.cambiar('GIRANDO',t)
            return Mando(min(.1,1.5*rho)*max(0.,cos(error)),sat(2*error,.5))
        if self.estado=='ALINEANDO':
            if rho>.04: return self.fallar('Posición fuera de tolerancia al alinear',t)
            if abs(yaw)>.025: return Mando(w=sat(2*yaw,.5))
            self.pit_t=t
            return self.cambiar('VERIFICANDO',t)
        if self.estado in ('VERIFICANDO','INTERCAMBIO'):
            if rho>.04 or abs(yaw)>pi/30: return self.fallar('Llegada odométrica fuera de tolerancia',t)
            if not detenido:
                if self.estado=='INTERCAMBIO': return self.fallar('Movimiento durante intercambio',t)
                self.fase_t=t; return Mando()
            if self.estado=='VERIFICANDO':
                if t-self.fase_t<.25: return Mando()
                if self.dock==1 and self.paradas==4*(self.vueltas+1):
                    if self.pieza is not None: return self.fallar('Retorno con pieza',t)
                    self.vueltas+=1
                    self.eventos.append((t,'VUELTA_OK',self.dock,self.pieza))
                    if self.vueltas==self.vueltas_objetivo:
                        return self.cambiar('FIN',t)
                    # La llegada a E1 cierra la vuelta anterior y comienza
                    # la carga de la siguiente; no se reinicia el pit ni la pose.
                dx,dy,a=error_acople(p,self.dock)
                b=self.brazos[self.dock]; b.cuna=self.pieza
                self.resultado=self.estaciones[self.dock].cambiar(PoseDock(dx,dy,degrees(a)),self.pieza)
                if not self.resultado.ok: return self.fallar(self.resultado.error,t)
                return self.cambiar('INTERCAMBIO',t)
            if t-self.fase_t>=self.resultado.t_cambio:
                self.pieza=self.resultado.pieza_dejo; self.paradas+=1
                self.eventos.append((t,'INTERCAMBIO_OK',self.dock,self.pieza))
                self.dock=self.dock%4+1; self.tramo_t=t; self.pit_t=None
                return self.cambiar('GIRANDO',t)
            return Mando()
        return self.fallar('Estado desconocido',t)


def main():
    import argparse,time
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--simulacion',action='store_true',required=True)
    p.add_argument('--vueltas',type=int,choices=range(1,5),default=1)
    args=p.parse_args()
    import rclpy
    from rclpy.node import Node
    from rclpy.signals import SignalHandlerOptions
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import Odometry
    from std_msgs.msg import Bool
    class Nodo(Node):
        def __init__(self):
            super().__init__('granprix_vuelta_ros')
            self.pub=self.create_publisher(Twist,'/cmd_vel',10)
            self.create_subscription(Odometry,'/odom',self.odom_cb,10)
            self.create_subscription(Bool,'/sim/collision',self.col_cb,10)
            self.odom=None; self.ot=self.ct=None; self.col=False; self.detenido=False
            self.vuelta=Vuelta(args.vueltas); self.inicio=time.monotonic(); self.activo=False; self.fin=None; self.indice=0
            self.create_timer(.05,self.tick)
        def odom_cb(self,m):
            p=m.pose.pose.position; q=m.pose.pose.orientation; v=m.twist.twist
            vals=(p.x,p.y,q.x,q.y,q.z,q.w,v.linear.x,v.linear.y,v.angular.z)
            if not all(isfinite(x) for x in vals) or abs(q.x*q.x+q.y*q.y+q.z*q.z+q.w*q.w-1)>.01:
                self.odom=None; self.ot=None; return
            self.odom=Pose(p.x,p.y,atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z)))
            self.detenido=hypot(v.linear.x,v.linear.y)<.005 and abs(v.angular.z)<.02
            self.ot=time.monotonic()
        def col_cb(self,m):
            self.ct=time.monotonic(); self.col=m.data
            if self.col and self.activo:
                self.vuelta.fallar('Colisión',self.ct); self.pub.publish(Twist())
        def tick(self):
            t=time.monotonic(); exclusivo=self.count_publishers('/cmd_vel')==1
            fresco=all(x is not None and 0<=t-x<=.5 for x in (self.ot,self.ct))
            seguro=fresco and exclusivo and not self.col
            if not self.activo:
                if seguro and self.detenido:
                    self.activo=True
                elif t-self.inicio<5.: return
                else: self.vuelta.fallar('No hay sensores de simulación, robot detenido o mando exclusivo',t)
            mando=self.vuelta.paso(t,self.odom,self.detenido,seguro)
            if self.activo or exclusivo:
                m=Twist(); m.linear.x=mando.v; m.angular.z=mando.w; self.pub.publish(m)
            for _,estado,dock,pieza in self.vuelta.eventos[self.indice:]:
                self.get_logger().info(f'E{dock} {estado}; pieza={pieza or "vacío"}')
                if estado=='VUELTA_OK':
                    self.get_logger().info(f'Vuelta {self.vuelta.vueltas}/{self.vuelta.vueltas_objetivo} completada')
            self.indice=len(self.vuelta.eventos)
            if self.vuelta.estado in ('FIN','FALLA') and self.fin is None:
                self.fin=t
                self.get_logger().info(f'{self.vuelta.estado}: {self.vuelta.vueltas}/{self.vuelta.vueltas_objetivo} vueltas; {self.vuelta.paradas}/{4*self.vuelta.vueltas_objetivo} intercambios lógicos; {self.vuelta.motivo}')
    rclpy.init(args=[],signal_handler_options=SignalHandlerOptions.NO)
    nodo=None
    try:
        nodo=Nodo()
        while rclpy.ok() and (nodo.fin is None or time.monotonic()-nodo.fin<.5):
            rclpy.spin_once(nodo,timeout_sec=.1)
    except KeyboardInterrupt:
        if nodo: nodo.get_logger().warn('Cancelado por operador')
    finally:
        try:
            if nodo and rclpy.ok() and nodo.activo:
                for _ in range(3): nodo.pub.publish(Twist()); time.sleep(.05)
        finally:
            if nodo: nodo.destroy_node()
            if rclpy.ok(): rclpy.shutdown()

if __name__=='__main__': main()
