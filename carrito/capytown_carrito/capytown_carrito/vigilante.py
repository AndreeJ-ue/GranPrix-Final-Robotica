#!/usr/bin/env python3
"""vigilante: el único nodo que publica /cmd_vel. Las reglas están en core/vigilancia.py.

PROVISIONAL: la plantilla del curso trae `vigilante_red` con `twist_mux`. Cuando llegue, este nodo
se reemplaza y el piloto publica en la entrada de twist_mux que corresponda.

Suscribe  /cmd_vel_auto (piloto), /granprix/enlace (puente, 10 Hz), /granprix/bandera,
          /granprix/orden ("estop" enclava, "reanudar" libera el E-STOP y el "enlace_perdido")
Publica   /cmd_vel (30 Hz, cero salvo que todo esté bien),
          /vigilante/estado ("ok" o el motivo; 2 Hz y en cada cambio: el piloto pausa sus relojes)
"""
import json

import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node
from std_msgs.msg import Bool, String

from .core.vigilancia import Vigilancia


class Vigilante(Node):
    def __init__(self):
        super().__init__("vigilante")
        self.declare_parameters("", [("latido_max", 1.5), ("orden_max", 0.3), ("rate", 30.0)])
        gp = lambda n: self.get_parameter(n).value
        self.V = Vigilancia(gp("latido_max"), gp("orden_max"))
        self.motivo_prev = "inicio"
        self.pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.pub_estado = self.create_publisher(String, "/vigilante/estado", 10)
        self.create_subscription(Twist, "/cmd_vel_auto",
                                 lambda m: self.V.orden_piloto(self.ahora(), m.linear.x, m.angular.z), 10)
        self.create_subscription(Bool, "/granprix/enlace", lambda m: self.V.latido(self.ahora(), m.data), 10)
        self.create_subscription(String, "/granprix/bandera", lambda m: self.V.bandera(m.data), 10)
        self.create_subscription(String, "/granprix/orden", self.on_orden, 10)
        self.create_timer(1.0 / gp("rate"), self.tick)
        self.create_timer(0.5, self.publicar_estado)

    def ahora(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def on_orden(self, msg):
        try:
            m = json.loads(msg.data)
            cmd = m.get("cmd", "") if isinstance(m, dict) else str(m)
        except ValueError:
            cmd = msg.data.strip()
        self.V.comando(cmd)
        if cmd in ("estop", "reanudar"):
            self.get_logger().warn(f"orden {cmd}")

    def tick(self):
        v, w, motivo = self.V.salida(self.ahora())
        out = Twist()
        out.linear.x, out.angular.z = v, w
        self.pub.publish(out)
        if motivo != self.motivo_prev:
            self.motivo_prev = motivo
            self.publicar_estado()
            if motivo:
                self.get_logger().warn(f"parada: {motivo}")
            else:
                self.get_logger().info("pasa la orden del piloto")

    def publicar_estado(self):
        self.pub_estado.publish(String(data=self.motivo_prev or "ok"))


def main(args=None):
    rclpy.init(args=args)
    node = Vigilante()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if rclpy.ok():                  # con Ctrl+C el contexto ya cerró: no publicar
            node.pub.publish(Twist())
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
