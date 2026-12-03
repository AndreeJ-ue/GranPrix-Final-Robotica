"""Ejecutor experimental de UN tramo en simulación. Metros, radianes, segundos.
No utiliza /sim/pose, no realiza pits ni sustituye al vigilante del curso.
Ejecutar desde la raíz: python3 -m carrito.ejecutor --simulacion
"""
from dataclasses import dataclass
from math import copysign, isfinite
from .calibracion import Calibrador
from .navegacion import DOCKS, planificar_tramo


@dataclass(frozen=True)
class Orden:
    estado: str
    v: float = 0.0
    w: float = 0.0


class Ejecutor:
    """Secuencia temporal en lazo abierto; un reloj monotónico externo."""
    def __init__(self, plan, v=0.10, w=0.50):
        if not (0 < v <= 0.20 and 0 < w <= 0.80):
            raise ValueError('Velocidades fuera de los límites')
        d, a = plan.distancia_comandada, plan.giro_comandado
        if not (isfinite(d) and isfinite(a) and 0 <= d <= 4 and abs(a) <= 7):
            raise ValueError('Plan fuera del rango experimental')
        self.fases = []
        if abs(a) > 1e-9:
            self.fases += [(Orden('GIRANDO', w=copysign(w, a)), abs(a)/w),
                           (Orden('PAUSA'), 0.35)]
        if d > 1e-9:
            self.fases.append((Orden('AVANZANDO', v=v), d/v))
        self.i = 0
        self.inicio = self.ultimo = None
        self.estado = 'LISTO'
        self.motivo = ''

    def fallar(self, motivo):
        self.estado, self.motivo = 'FALLA', motivo
        return Orden('FALLA')

    def paso(self, ahora, sensores_ok=True, colision=False, exclusivo=True):
        if self.estado in ('FIN', 'FALLA'):
            return Orden(self.estado)
        if not isfinite(ahora):
            return self.fallar('reloj inválido')
        if not sensores_ok or colision or not exclusivo:
            return self.fallar('sensor ausente, colisión o mando concurrente')
        if self.ultimo is not None and not 0 <= ahora-self.ultimo <= 0.25:
            return self.fallar('intervalo de control inválido')
        self.ultimo = ahora
        if self.inicio is None:
            self.inicio = ahora
        if self.i < len(self.fases) and ahora-self.inicio >= self.fases[self.i][1]:
            self.i += 1
            self.inicio = ahora
        if self.i >= len(self.fases):
            self.estado = 'FIN'
            return Orden('FIN')
        orden = self.fases[self.i][0]
        self.estado = orden.estado
        return orden


def main():
    import argparse
    import time
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--simulacion', action='store_true', required=True,
                        help='Confirmar que el robot físico está desconectado')
    args = parser.parse_args()
    import rclpy
    from rclpy.node import Node
    from rclpy.signals import SignalHandlerOptions
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import Odometry
    from std_msgs.msg import Bool

    class Nodo(Node):
        def __init__(self):
            super().__init__('granprix_ejecutor_prueba')
            self.pub = self.create_publisher(Twist, '/cmd_vel', 10)
            self.odom_t = self.col_t = None
            self.colision = False
            self.create_subscription(Odometry, '/odom', self.odom, 10)
            self.create_subscription(Bool, '/sim/collision', self.col, 10)
            self.ej = Ejecutor(planificar_tramo(DOCKS[1], 2, Calibrador()))
            self.inicio = time.monotonic()
            self.moviendo = False
            self.ultimo_estado = ''
            self.fin_t = None
            self.create_timer(0.05, self.tick)

        def odom(self, msg):
            p, q = msg.pose.pose.position, msg.pose.pose.orientation
            if all(isfinite(z) for z in (p.x,p.y,q.x,q.y,q.z,q.w)):
                self.odom_t = time.monotonic()
            else:
                self.odom_t = None

        def col(self, msg):
            self.col_t = time.monotonic()
            self.colision = msg.data
            if self.colision and self.moviendo:
                self.ej.fallar('colisión detectada')
                self.pub.publish(Twist())

        def tick(self):
            t = time.monotonic()
            ok = all(s is not None and t-s <= 0.5 for s in (self.odom_t,self.col_t))
            exclusivo = self.count_publishers('/cmd_vel') == 1
            if not self.moviendo:
                if ok and exclusivo and not self.colision:
                    self.moviendo = True
                elif t-self.inicio < 5.0:
                    return  # no interferir con otro controlador mientras espera
                else:
                    self.ej.fallar('no hay sensores de simulación o /cmd_vel no es exclusivo')
            orden = self.ej.paso(t, ok, self.colision, exclusivo)
            if self.moviendo or exclusivo:
                msg = Twist(); msg.linear.x = orden.v; msg.angular.z = orden.w
                self.pub.publish(msg)
            if orden.estado != self.ultimo_estado:
                self.get_logger().info(orden.estado + (' — '+self.ej.motivo if self.ej.motivo else ''))
                self.ultimo_estado = orden.estado
            if orden.estado in ('FIN','FALLA') and self.fin_t is None:
                self.fin_t = t

    rclpy.init(args=[], signal_handler_options=SignalHandlerOptions.NO)
    node = None
    try:
        node = Nodo()
        while rclpy.ok() and (node.fin_t is None or time.monotonic()-node.fin_t < 0.5):
            rclpy.spin_once(node, timeout_sec=0.1)
    except KeyboardInterrupt:
        if node is not None:
            node.get_logger().warn('Prueba cancelada')
    finally:
        try:
            if node is not None and rclpy.ok() and node.moviendo:
                for _ in range(3):
                    node.pub.publish(Twist()); time.sleep(0.05)
        finally:
            if node is not None:
                node.destroy_node()
            if rclpy.ok():
                rclpy.shutdown()


if __name__ == '__main__':
    main()
