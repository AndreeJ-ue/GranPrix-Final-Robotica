#!/usr/bin/env python3
"""prueba_tramo: una recta o un giro sueltos para medir el carrito real (jueves en el laboratorio).

Mide lo que el informe necesita y lo que hay que poner en carrito.yaml:
  recta  avanza `distancia` a `v`, con o sin retención de rumbo (k_rumbo). Al final mide con cinta
         el avance real y el desvío lateral: avance_real / distancia = cd, desvío = deriva.
  giro   gira `angulo` grados en el sitio, en lazo abierto. La IMU mide el giro real:
         giro_IMU / angulo = ca, y si sale NEGATIVO la IMU está invertida (no usar k_rumbo).

Antes de moverse queda quieto 2 s para estimar el sesgo del giróscopo, igual que el piloto.
Publica DIRECTO en /cmd_vel: correr solo, sin piloto ni vigilante, con el bringup corriendo,
espacio libre adelante y alguien listo para levantar el carrito. Ctrl+C lo detiene.

    ros2 run capytown_carrito prueba_tramo --ros-args -p modo:=recta -p k_rumbo:=0.0
    ros2 run capytown_carrito prueba_tramo --ros-args -p modo:=recta -p k_rumbo:=2.0
    ros2 run capytown_carrito prueba_tramo --ros-args -p modo:=giro -p angulo:=90.0
    # como el piloto con giro_odom (7 dic): el giro termina cuando /odom llega al ángulo, y la
    # recta sostiene el rumbo de /odom con k_rumbo
    ros2 run capytown_carrito prueba_tramo --ros-args -p modo:=giro -p angulo:=90.0 -p cerrado:=true
    ros2 run capytown_carrito prueba_tramo --ros-args -p modo:=recta -p cerrado:=true -p k_rumbo:=2.0
"""
import math
import time

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Imu

QUIETO = 2.0          # s para estimar el sesgo del giróscopo
ESPERA_ODOM = 10.0    # s máximos esperando la primera odometría


def _yaw(q):
    return math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))


class PruebaTramo(Node):
    def __init__(self):
        super().__init__("prueba_tramo")
        self.declare_parameters("", [
            ("modo", "recta"), ("distancia", 2.0), ("angulo", 90.0), ("v", 0.10), ("w", 0.5),
            ("k_rumbo", 0.0), ("w_rumbo_max", 0.15), ("topico_imu", "/imu"),
            ("cerrado", False), ("topico_odom", "/odom"), ("kp_giro", 1.5), ("w_giro_min", 0.25), ("tol_giro_grados", 2.0),
        ])
        gp = lambda n: self.get_parameter(n).value
        self.modo, self.k, self.wmax = gp("modo"), gp("k_rumbo"), gp("w_rumbo_max")
        self.v, self.w = min(abs(gp("v")), 0.20), min(abs(gp("w")), 0.8)
        self.dist, self.ang = gp("distancia"), math.radians(gp("angulo"))
        self.cerrado, self.kp_giro, self.w_min = bool(gp("cerrado")), gp("kp_giro"), gp("w_giro_min")
        self.tol = math.radians(gp("tol_giro_grados"))
        if self.modo not in ("recta", "giro"):
            raise SystemExit("modo debe ser recta o giro")
        self.t_mov = self.dist / self.v if self.modo == "recta" else abs(self.ang) / self.w
        if self.cerrado and self.modo == "giro":
            self.t_mov *= 3.0                  # límite de seguridad: termina antes, al llegar al ángulo

        self.pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.create_subscription(Odometry, gp("topico_odom"), self.on_odom, 20)
        self.create_subscription(Imu, gp("topico_imu"), self.on_imu, qos_profile_sensor_data)
        self.odom = self.odom0 = None
        self.t_odom = None
        self.n_imu, self.suma_wz, self.sesgo = 0, 0.0, 0.0
        self.yaw, self.t_imu = 0.0, None
        self.t0 = time.time()
        self.fase = "quieto"
        self.create_timer(1 / 30, self.tick)
        self.get_logger().info(f"{self.modo}: {self.t_mov:.1f} s de movimiento, k_rumbo {self.k}. "
                               f"Quieto {QUIETO:.0f} s para el sesgo del giróscopo...")

    def on_odom(self, m):
        p = m.pose.pose
        self.odom = (p.position.x, p.position.y, _yaw(p.orientation))

    def on_imu(self, m):
        t, wz = time.time(), m.angular_velocity.z
        if self.fase == "quieto":
            self.n_imu += 1
            self.suma_wz += wz
        elif self.t_imu is not None:
            self.yaw += (wz - self.sesgo) * min(t - self.t_imu, 0.2)
        self.t_imu = t

    def tick(self):
        # al arrancar, ROS puede tardar más de 2 s en encontrar los tópicos: esperar a la odometría
        if self.fase == "quieto" and self.odom is None and time.time() - self.t0 < ESPERA_ODOM:
            return
        if self.fase == "quieto" and self.t_odom is None:
            self.t_odom = self.t0 = time.time()      # los 2 s quieto cuentan desde la primera odometría
        t = time.time() - self.t0
        cmd = Twist()
        if self.fase == "quieto" and t >= QUIETO:
            if self.odom is None:
                self.get_logger().error("no llega /odom: ¿corre el bringup?")
                return self.terminar()
            if self.n_imu == 0:
                self.get_logger().warn("no llega la IMU: sigo sin ella (sin retención ni medida de giro)")
            else:
                self.sesgo = self.suma_wz / self.n_imu
                self.get_logger().info(f"IMU: {self.n_imu / QUIETO:.0f} Hz, sesgo {self.sesgo:+.4f} rad/s")
            self.odom0, self.fase, self.t_ini = self.odom, "moviendo", t
        if self.fase == "moviendo":
            if t - self.t_ini >= self.t_mov:
                return self.terminar()
            d_odom = math.atan2(math.sin(self.odom[2] - self.odom0[2]), math.cos(self.odom[2] - self.odom0[2]))
            if self.modo == "recta":
                cmd.linear.x = self.v
                rumbo = d_odom if self.cerrado else (self.yaw if self.n_imu else None)
                if self.k > 0 and rumbo is not None:
                    cmd.angular.z = max(-self.wmax, min(self.wmax, -self.k * rumbo))
            elif self.cerrado:
                err = math.atan2(math.sin(self.ang - d_odom), math.cos(self.ang - d_odom))
                if abs(err) <= self.tol:
                    return self.terminar()
                cmd.angular.z = math.copysign(min(self.w, max(self.w_min, self.kp_giro * abs(err))), err)
            else:
                cmd.angular.z = math.copysign(self.w, self.ang)
        self.pub.publish(cmd)

    def terminar(self):
        for _ in range(5):
            self.pub.publish(Twist())
            time.sleep(0.05)
        if self.odom0 is not None and self.odom is not None:
            x0, y0, th0 = self.odom0
            dx, dy = self.odom[0] - x0, self.odom[1] - y0
            av = dx * math.cos(th0) + dy * math.sin(th0)
            lat = -dx * math.sin(th0) + dy * math.cos(th0)
            giro_odom = math.degrees(math.atan2(math.sin(self.odom[2] - th0), math.cos(self.odom[2] - th0)))
            imu = f"{math.degrees(self.yaw):+.1f}°" if self.n_imu else "sin IMU"
            if self.modo == "recta":
                self.get_logger().info(
                    f"RECTA comandada {self.dist:.3f} m (k_rumbo {self.k}). Odometría: avance {av:.3f} m, "
                    f"lateral {lat * 100:+.1f} cm, rumbo {giro_odom:+.1f}°. IMU: rumbo {imu}. "
                    f"AHORA mide con cinta el avance real y el desvío lateral: cd = avance_real / {self.dist:.3f}")
            else:
                ca = f"{self.yaw / self.ang:.3f}" if self.n_imu else "?"
                self.get_logger().info(
                    f"GIRO {'cerrado con /odom' if self.cerrado else 'por tiempo'} {math.degrees(self.ang):+.1f}°. "
                    f"IMU: {imu} (ca = {ca}). "
                    f"Odometría: {giro_odom:+.1f}°. Si la IMU da el signo contrario, está invertida.")
        self.fase = "fin"
        raise SystemExit


def main(args=None):
    rclpy.init(args=args)
    node = PruebaTramo()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        node.pub.publish(Twist())
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
