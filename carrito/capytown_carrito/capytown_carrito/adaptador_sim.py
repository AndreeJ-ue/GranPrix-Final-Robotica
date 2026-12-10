#!/usr/bin/env python3
"""adaptador_sim: tags virtuales del simulador de V2.5 -> /tag/pose, para correr el MISMO piloto
en el simulador Yahboom (RViz) que en el carrito. Solo para el simulador: en el carrito publica
/tag/pose el nodo vision_tag con la cámara real. No lanzar los dos juntos.

El detector `tags_virtuales` de V2.5 publica en /granprix/sim/tag_pose/e<n> la pose del carrito
en el marco del circuito ("granprix_circuito", ya sin el corrimiento de 0,6 m de arena_rc1), con
los mismos docks que los nuestros. Aquí se pasa al marco del dock: rel = relativa(dock, pose).

Suscribe  /granprix/sim/tag_pose/e1..e4 (PoseStamped)
Publica   /tag/pose (PoseStamped, frame "dock<n>", igual que vision_tag)
"""
import math

import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data

from .core.geometria import pose_dock, relativa


def _yaw(q):
    return math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))


class AdaptadorSim(Node):
    def __init__(self):
        super().__init__("adaptador_sim")
        # ocultar: 0 = se ven todos; N = el tag de EN no se ve; -1 = ninguno (cámara tapada)
        #   ros2 param set /adaptador_sim ocultar 2
        self.declare_parameters("", [("prefijo", "/granprix/sim/tag_pose/e"), ("alcance", 0.75), ("ocultar", 0)])
        self.alcance = self.get_parameter("alcance").value
        self.pub = self.create_publisher(PoseStamped, "/tag/pose", 20)
        pre = self.get_parameter("prefijo").value
        for n in (1, 2, 3, 4):
            self.create_subscription(PoseStamped, f"{pre}{n}", lambda m, n=n: self.on_tag(n, m),
                                     qos_profile_sensor_data)
        self.get_logger().info(f"adaptador_sim: {pre}1..4 -> /tag/pose")

    def on_tag(self, n, m):
        ocultar = self.get_parameter("ocultar").value
        if ocultar == -1 or ocultar == n:
            return
        p = m.pose
        rel = relativa(pose_dock(n), (p.position.x, p.position.y, _yaw(p.orientation)))
        if math.hypot(rel[0], rel[1]) > self.alcance:        # la cámara real no lo vería tan lejos
            return
        out = PoseStamped()
        out.header.stamp = m.header.stamp
        out.header.frame_id = f"dock{n}"
        out.pose.position.x, out.pose.position.y = rel[0], rel[1]
        out.pose.orientation.z, out.pose.orientation.w = math.sin(rel[2] / 2), math.cos(rel[2] / 2)
        self.pub.publish(out)


def main(args=None):
    rclpy.init(args=args)
    node = AdaptadorSim()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
