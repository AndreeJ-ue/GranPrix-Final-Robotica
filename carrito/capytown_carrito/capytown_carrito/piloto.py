#!/usr/bin/env python3
"""piloto: adaptador ROS de core/logica_piloto.py (control_odometria + maquina_pit del curso).

Toda la lógica vive en LogicaPiloto y se prueba sin ROS contra core/mundo.py (test_piloto.py).
Este nodo solo traduce mensajes y llama a `paso` a 30 Hz con la hora del sistema (NTP de Race
Control): los `ts` del contrato y las ventanas de vuelta se comparan con los de las estaciones.

Suscribe
  /odom                  nav_msgs/Odometry (odom_corrector, calibrado en RC-0)
  /tag/pose              PoseStamped frame "dockN" de vision_tag
  /granprix/estado       String JSON: granprix/carrera/estado (tanda, fase, equipos)
  /granprix/turno        String JSON: granprix/eq05/turno (autorizado)
  /granprix/bandera      String: verde | roja
  /estacion/estado       String JSON {"n": 2, "msg": {...}}
  /estacion/resultado    String JSON {"n": 2, "msg": {...}}
  /estacion/turno        String JSON {"n": 2, "msg": {"equipo": 5}} (opcional: el ACL actual no lo deja leer)
  /granprix/orden        String JSON {"cmd": "iniciar" | "reset_carrito" | ...}
  /vigilante/estado      String: "ok" o el motivo de parada (pausa los relojes del tramo)
  <topico_imu>           sensor_msgs/Imu (/imu en el carrito, /imu/data_raw en el simulador):
                         retención de rumbo en la recta si k_rumbo > 0
Publica
  /cmd_vel_auto          Twist (lo filtra el vigilante, o twist_mux de la plantilla)
  /tf                    map -> odom (REP-105), corregido en cada medición del pit
  /tag/activar           Bool: la visión mide solo cuando hace falta
  /pit/medicion          PoseStamped de la medición aceptada (va al bag)
  /pit/calibracion       Vector3Stamped x = cd, y = ca (va al bag)
  /estacion/solicitud    String JSON del contrato (el puente la manda a granprix/estacion/<dock>/solicitud)
  /carrito/evento        String JSON del contrato (pit_ok, reintento)
  /carrito/vuelta        String JSON del contrato
  /carrito/estado        String JSON con el resumen (telemetría y tablero)
  /carrito/pit           String JSON con una fila de pits.csv al terminar cada parada
"""
import json
import math
import time
from dataclasses import asdict

import rclpy
from geometry_msgs.msg import PoseStamped, TransformStamped, Twist, Vector3Stamped
from nav_msgs.msg import Odometry
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Imu
from rclpy.node import Node
from std_msgs.msg import Bool, String
from tf2_ros import TransformBroadcaster

from .core import geometria
from .core.fsm import Estado
from .core.logica_piloto import LogicaPiloto, Parametros


def yaw(q):
    return math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))


def _json(msg):
    try:
        return json.loads(msg.data)
    except ValueError:
        return None


class Piloto(Node):
    def __init__(self):
        super().__init__("piloto")
        d = Parametros()
        self.declare_parameters("", [
            ("equipo", d.equipo), ("vueltas", d.vueltas), ("v", d.v), ("w", d.w), ("alpha", d.alpha),
            ("pre_dock", d.pre_dock), ("cd_inicial", 1.0), ("ca_inicial", 1.0), ("rate", 30.0),
            ("k_rumbo", d.k_rumbo), ("w_rumbo_max", d.w_rumbo_max), ("topico_imu", "/imu"),
            ("giro_odom", d.giro_odom), ("kp_giro", d.kp_giro), ("w_giro_min", d.w_giro_min),
            ("tol_giro_grados", 2.0), ("rumbo_vision", d.rumbo_vision), ("acople_suave", d.acople_suave), ("t_intercambio", d.t_intercambio), ("topico_odom", "/odom"),
            ("apuntar", d.apuntar), ("lado", 2.0), ("reintentos", d.reintentos), ("acople_linea", d.acople_linea), ("frac_listo", d.frac_listo), ("dist_max_tag", d.dist_max_tag),
            ("t_aproximacion", d.t_aproximacion), ("t_acoplando", d.t_acoplando), ("tag_x", d.tag_en_dock[0]),
        ])
        gp = lambda n: self.get_parameter(n).value
        geometria.fijar_lado(gp("lado"))
        self.L = LogicaPiloto(Parametros(equipo=gp("equipo"), vueltas=gp("vueltas"), v=gp("v"), w=gp("w"),
                                         alpha=gp("alpha"), pre_dock=gp("pre_dock"),
                                         k_rumbo=gp("k_rumbo"), w_rumbo_max=gp("w_rumbo_max"),
                                         giro_odom=bool(gp("giro_odom")), kp_giro=gp("kp_giro"),
                                         w_giro_min=gp("w_giro_min"),
                                         tol_giro=math.radians(gp("tol_giro_grados")),
                                         rumbo_vision=bool(gp("rumbo_vision")),
                                         acople_suave=bool(gp("acople_suave")),
                                         t_intercambio=float(gp("t_intercambio")),
                                         apuntar=bool(gp("apuntar")), reintentos=int(gp("reintentos")), acople_linea=bool(gp("acople_linea")), frac_listo=float(gp("frac_listo")),
                                         dist_max_tag=float(gp("dist_max_tag")),
                                         t_aproximacion=float(gp("t_aproximacion")),
                                         t_acoplando=float(gp("t_acoplando")),
                                         tag_en_dock=(float(gp("tag_x")), 0.0)))
        # escalas que dejó el calentamiento o la tanda anterior: la primera vuelta llega mejor
        self.L.cal.cd, self.L.cal.ca = float(gp("cd_inicial")), float(gp("ca_inicial"))
        self.n_pits = 0
        self.estado_prev = None

        self.pub_cmd = self.create_publisher(Twist, "/cmd_vel_auto", 10)
        self.pub_activar = self.create_publisher(Bool, "/tag/activar", 10)
        self.pub_med = self.create_publisher(PoseStamped, "/pit/medicion", 10)
        self.pub_cal = self.create_publisher(Vector3Stamped, "/pit/calibracion", 10)
        self.pub = {c: self.create_publisher(String, top, 10) for c, top in (
            ("solicitud", "/estacion/solicitud"), ("evento", "/carrito/evento"), ("vuelta", "/carrito/vuelta"),
            ("estado", "/carrito/estado"), ("pit", "/carrito/pit"))}
        self.tf = TransformBroadcaster(self)

        self.create_subscription(Odometry, self.get_parameter("topico_odom").value, self.on_odom, 20)
        self.create_subscription(PoseStamped, "/tag/pose", self.on_tag, 20)
        self.create_subscription(String, "/granprix/estado", lambda m: self.L.carrera(_json(m)), 10)
        self.create_subscription(String, "/granprix/turno", lambda m: self.L.turno(_json(m)), 10)
        self.create_subscription(String, "/granprix/bandera", lambda m: self.L.bandera(m.data), 10)
        self.create_subscription(String, "/estacion/estado", self.on_est_estado, 10)
        self.create_subscription(String, "/estacion/resultado", self.on_est_resultado, 10)
        self.create_subscription(String, "/estacion/turno", self.on_est_turno, 10)
        self.create_subscription(String, "/granprix/orden", self.on_orden, 10)
        self.create_subscription(String, "/vigilante/estado", lambda m: self.L.vigilante(m.data), 10)
        self.create_subscription(Imu, gp("topico_imu"),
                                 lambda m: self.L.imu(time.time(), m.angular_velocity.z), qos_profile_sensor_data)
        self.create_timer(1.0 / gp("rate"), self.tick)
        self.create_timer(0.5, self.publicar_estado)
        self.get_logger().info(f"piloto listo: equipo {gp('equipo')}, cd {self.L.cal.cd}, ca {self.L.cal.ca}, "
                               + (f"giro y rumbo con /odom (k_rumbo {gp('k_rumbo')})" if gp('giro_odom') else
                                f"rumbo IMU {'k=' + str(gp('k_rumbo')) + ' en ' + gp('topico_imu') if gp('k_rumbo') > 0 else 'apagado'}"))

    # ------------------------------------------------------------ entradas
    def on_odom(self, msg):
        p = msg.pose.pose
        # hora de llegada: la odometría llega a 50 Hz con poco retraso, y así no dependemos de cómo
        # selle el bringup. El historial permite asociar cada foto con la odometría de su instante.
        self.L.odom((p.position.x, p.position.y, yaw(p.orientation)), time.time())

    def on_tag(self, msg):
        fid = msg.header.frame_id
        if fid.startswith("dock") and fid[4:].isdigit():
            p = msg.pose
            st = msg.header.stamp
            ahora = time.time()
            # vision_tag sella con la hora de la foto (time.time() de la captura); sin sello, la de llegada
            t_foto = st.sec + st.nanosec * 1e-9 if st.sec > 0 else ahora
            self.L.tag(t_foto, int(fid[4:]), (p.position.x, p.position.y, yaw(p.orientation)), ahora=ahora)

    def on_est_estado(self, msg):
        m = _json(msg)
        if m and "n" in m:
            self.L.estacion_estado(int(m["n"]), m.get("msg"))

    def on_est_turno(self, msg):
        m = _json(msg)
        if m and "n" in m:
            self.L.estacion_turno(int(m["n"]), m.get("msg"))

    def on_est_resultado(self, msg):
        m = _json(msg)
        if m and "n" in m:
            self.L.resultado_estacion(int(m["n"]), m.get("msg"))

    def on_orden(self, msg):
        m = _json(msg)
        cmd = m.get("cmd") if isinstance(m, dict) else msg.data.strip()
        self.L.orden(cmd, time.time())

    # ------------------------------------------------------------ ciclo
    def tick(self):
        t = time.time()
        v, w, msgs = self.L.paso(t)
        cmd = Twist()
        cmd.linear.x, cmd.angular.z = float(v), float(w)
        self.pub_cmd.publish(cmd)
        self.pub_activar.publish(Bool(data=self.L.estado is Estado.ACOPLANDO))
        for canal, m in msgs:
            if canal == "medicion":
                dock, rel = m
                out = PoseStamped()
                out.header.stamp = self.get_clock().now().to_msg()
                out.header.frame_id = f"dock{dock}"
                out.pose.position.x, out.pose.position.y = rel[0], rel[1]
                out.pose.orientation.z, out.pose.orientation.w = math.sin(rel[2] / 2), math.cos(rel[2] / 2)
                self.pub_med.publish(out)
            elif canal == "calibracion":
                out = Vector3Stamped()
                out.header.stamp = self.get_clock().now().to_msg()
                out.vector.x, out.vector.y = m
                self.pub_cal.publish(out)
            else:
                self.pub[canal].publish(String(data=json.dumps(m)))
        while self.n_pits < len(self.L.pits):
            self.pub["pit"].publish(String(data=json.dumps(asdict(self.L.pits[self.n_pits]))))
            self.n_pits += 1
        if self.L.estado is not self.estado_prev:
            self.get_logger().info(f"{self.L.estado.value} ({self.L.fsm.historial[-1][2]})")
            self.estado_prev = self.L.estado
        self.publicar_tf()

    def publicar_tf(self):
        x, y, th = self.L.map_odom
        tf = TransformStamped()
        tf.header.stamp = self.get_clock().now().to_msg()
        tf.header.frame_id, tf.child_frame_id = "map", "odom"
        tf.transform.translation.x, tf.transform.translation.y = x, y
        tf.transform.rotation.z, tf.transform.rotation.w = math.sin(th / 2), math.cos(th / 2)
        self.tf.sendTransform(tf)

    def publicar_estado(self):
        self.pub["estado"].publish(String(data=json.dumps(self.L.resumen())))


def main(args=None):
    rclpy.init(args=args)
    node = Piloto()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if rclpy.ok():                  # con Ctrl+C el contexto ya cerró: no publicar
            node.pub_cmd.publish(Twist())
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
