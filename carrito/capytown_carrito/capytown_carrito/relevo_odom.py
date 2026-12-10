#!/usr/bin/env python3
"""relevo_odom: en el SIMULADOR, /odom -> /odom_eq05 (lo que en el carrito hace odom_corrector).

Fallas a pedido, sin reiniciar nada (ver core/relevo.py):
    ros2 param set /relevo_odom modo congelar     # o cortar, saltar, normal
"""
import math

import rclpy
from nav_msgs.msg import Odometry
from rclpy.node import Node

from .core.relevo import MODOS, Relevo


class RelevoOdom(Node):
    def __init__(self):
        super().__init__("relevo_odom")
        self.declare_parameters("", [("entrada", "/odom"), ("salida", "/odom_eq05"), ("modo", "normal")])
        gp = lambda n: self.get_parameter(n).value
        self.R = Relevo()
        self.modo_prev = "normal"
        self.pub = self.create_publisher(Odometry, gp("salida"), 20)
        self.create_subscription(Odometry, gp("entrada"), self.on_odom, 20)
        self.get_logger().info(f"relevo_odom: {gp('entrada')} -> {gp('salida')} (modos: {', '.join(MODOS)})")

    def on_odom(self, m):
        modo = self.get_parameter("modo").value
        if modo != self.modo_prev:
            self.get_logger().warn(f"modo de odometría: {modo}")
            self.modo_prev = modo
        p = m.pose.pose
        yaw = math.atan2(2 * (p.orientation.w * p.orientation.z + p.orientation.x * p.orientation.y),
                         1 - 2 * (p.orientation.y ** 2 + p.orientation.z ** 2))
        out = self.R.pasar((p.position.x, p.position.y, yaw), modo)
        if out is None:
            return
        m.pose.pose.position.x, m.pose.pose.position.y = out[0], out[1]
        m.pose.pose.orientation.x = m.pose.pose.orientation.y = 0.0
        m.pose.pose.orientation.z, m.pose.pose.orientation.w = math.sin(out[2] / 2), math.cos(out[2] / 2)
        self.pub.publish(m)


def main(args=None):
    rclpy.init(args=args)
    node = RelevoOdom()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
