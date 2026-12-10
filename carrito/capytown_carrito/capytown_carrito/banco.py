#!/usr/bin/env python3
"""banco: Race Control y las 4 estaciones de mentira, dentro del carrito, para las fases 2 y 3.

Permite dar vueltas reales con el carrito y los tags en el piso, sin broker, sin puente MQTT y
sin brazos. Reemplaza a puente_web: NO lanzar los dos juntos.

Publica   /granprix/enlace (Bool, 2 Hz), /granprix/estado y /granprix/turno (carrera, autorizado),
          /granprix/bandera (verde), /estacion/estado, /estacion/resultado
Suscribe  /estacion/solicitud (del piloto), /carrito/vuelta (para validarla como Race Control)

La estación valida la pose informada como el supervisor del curso (<= 4 cm y <= 6°), pasa a
CAMBIANDO y responde ok después de `t_cambio` segundos. Al llegar cada vuelta, la valida con la
misma regla que Race Control y lo escribe en el log.

    ros2 launch capytown_carrito banco.launch.py
    ros2 topic pub --once /granprix/orden std_msgs/String "{data: iniciar}"
"""
import json
import math
import time

import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool, String

DEJA = {None: "A", "A": "B", "B": "C", "C": None}


class Banco(Node):
    def __init__(self):
        super().__init__("banco")
        self.declare_parameters("", [("equipo", 5), ("t_cambio", 5.0), ("tol_cm", 4.0), ("tol_grados", 6.0),
                                     ("bandera", "verde")])   # ros2 param set /banco bandera roja
        gp = lambda n: self.get_parameter(n).value
        self.equipo, self.t_cambio = gp("equipo"), gp("t_cambio")
        self.tol = (gp("tol_cm") / 100, gp("tol_grados"))
        self.pits = []                         # (estacion, ts) de los resultados ok
        self.pub_enlace = self.create_publisher(Bool, "/granprix/enlace", 10)
        self.pub_carrera = self.create_publisher(String, "/granprix/estado", 10)
        self.pub_turno = self.create_publisher(String, "/granprix/turno", 10)
        self.pub_bandera = self.create_publisher(String, "/granprix/bandera", 10)
        self.pub_est = self.create_publisher(String, "/estacion/estado", 10)
        self.pub_res = self.create_publisher(String, "/estacion/resultado", 10)
        self.create_subscription(String, "/estacion/solicitud", self.on_solicitud, 10)
        self.create_subscription(String, "/carrito/vuelta", self.on_vuelta, 10)
        self.create_timer(0.5, self.latido)
        self.get_logger().info(f"banco: estaciones simuladas con cambio de {self.t_cambio} s")

    def _m(self, **campos):
        return {"v": 1, "ts": time.time(), **campos}

    def latido(self):
        self.pub_enlace.publish(Bool(data=True))
        self.pub_carrera.publish(String(data=json.dumps(self._m(tanda="BANCO", fase="carrera", equipos=[self.equipo]))))
        self.pub_turno.publish(String(data=json.dumps(self._m(autorizado=True, tanda="BANCO"))))
        bandera = self.get_parameter("bandera").value
        if bandera != getattr(self, "bandera_prev", "verde"):
            self.get_logger().warn(f"bandera {bandera}")
            self.bandera_prev = bandera
        self.pub_bandera.publish(String(data=bandera))

    def on_solicitud(self, msg):
        s = json.loads(msg.data)
        n, p = s["dock"], s["pose"]
        e_cm, e_g = math.hypot(p["dx"], p["dy"]) * 100, abs(p["dth"])
        if e_cm > self.tol[0] * 100 or e_g > self.tol[1]:
            self.get_logger().warn(f"E{n}: rechazo, pose {e_cm:.1f} cm {e_g:.1f}°")
            self.pub_res.publish(String(data=json.dumps({"n": n, "msg": self._m(equipo=s["equipo"], ok=False)})))
            return
        self.get_logger().info(f"E{n}: cambiando ({e_cm:.1f} cm, {e_g:.1f}°, trae {s.get('pieza_trae')})")
        self.pub_est.publish(String(data=json.dumps({"n": n, "msg": self._m(estado="CAMBIANDO")})))
        deja = DEJA.get(s.get("pieza_trae"))

        def listo():
            timer.cancel()
            ts = time.time()
            self.pits.append((n, ts))
            self.pub_est.publish(String(data=json.dumps({"n": n, "msg": self._m(estado="LISTA")})))

            def se_fue():                      # el carrito se aleja: la estación vuelve a esperar
                t_sal.cancel()
                self.pub_est.publish(String(data=json.dumps({"n": n, "msg": self._m(estado="ESPERANDO")})))
            t_sal = self.create_timer(4.0, se_fue)
            self.pub_res.publish(String(data=json.dumps({"n": n, "msg": {"v": 1, "ts": ts, "equipo": s["equipo"], "ok": True,
                                                                         "pieza_dejo": deja, "t_cambio": self.t_cambio}})))
        timer = self.create_timer(self.t_cambio, listo)

    def on_vuelta(self, msg):
        v = json.loads(msg.data)
        dentro = [e for e, ts in sorted(self.pits, key=lambda x: x[1]) if v["t_inicio"] - 1 <= ts <= v["t_fin"] + 1]
        valida = dentro == [1, 2, 3, 4]
        self.get_logger().info(f"vuelta {v['numero']}: {v['t_fin'] - v['t_inicio']:.1f} s, pits {dentro} -> "
                               f"{'VÁLIDA' if valida else 'INVÁLIDA'}")


def main(args=None):
    rclpy.init(args=args)
    node = Banco()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
