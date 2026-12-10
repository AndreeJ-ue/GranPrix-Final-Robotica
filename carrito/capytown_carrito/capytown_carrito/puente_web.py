#!/usr/bin/env python3
"""puente_web: ROS <-> MQTT con Race Control, y el tablero del equipo por HTTP en :8080.

PROVISIONAL: el curso entregará su propio `puente_mqtt` y `tablero_web` en la plantilla del carrito
(docs/arquitectura/03-microros-pi5-carrito.md). Este nodo usa los mismos tópicos ROS. Lo que decide
está en core/puente.py y se prueba sin ROS ni broker (test_puente.py); aquí solo se conecta.

MQTT (usuario carritoNN; la clave va en GRANPRIX_MQTT_CLAVE, nunca como parámetro):
  publica   granprix/eqNN/telemetria (5 Hz), granprix/eqNN/evento, granprix/eqNN/vuelta,
            granprix/estacion/<n>/solicitud, granprix/eqNN/conexion (sonda QoS 1 y Last Will)
  suscribe  granprix/carrera/#, granprix/eqNN/turno, granprix/estacion/+/estado y /resultado
ROS:
  publica   /granprix/enlace (Bool 10 Hz; False en cuanto el broker deja de confirmar la sonda),
            /granprix/estado, /granprix/turno, /granprix/bandera, /estacion/estado,
            /estacion/resultado (JSON {"n", "msg"}), /granprix/orden (órdenes del tablero),
            /estacion/turno (solo con leer_turno_estacion: true, si el ACL del curso lo permite)
  suscribe  /carrito/estado, /carrito/evento, /carrito/vuelta, /estacion/solicitud, /odom
HTTP (0.0.0.0:puerto_http):
  GET  /             web/index.html
  GET  /api/estado   JSON del tablero
  GET  /api/camara.jpg  último cuadro de /camara/image/compressed (de vision_tag); 404 si tiene más de 2 s
  POST /api/comando  {"cmd": "iniciar" | "estop" | "reanudar" | "reset_carrito" | "declarar",
                      "subtipo": "fisica" | "web" | "teleoperacion" | "software"}
  Toda acción salvo "iniciar" publica un evento de intervención. Si `token_http` no está vacío,
  los POST deben traer la cabecera X-Token.

Con `sin_mqtt: true` NO se conecta al broker ni publica /granprix/* ni /granprix/enlace: solo sirve
el tablero leyendo lo que publican el `banco` y el piloto (banco.launch.py lo lanza así). Sin
`sin_mqtt`, NO lanzar junto con `banco`: los dos publicarían lo mismo hacia el piloto.
Tablero (sección 8 del reto): además lee /carrito/pit, /vigilante/estado, /tag/estado, /tag/pose
(latencia), /odom (v, ω), `topico_imu` (Hz) y `topico_bateria` (std_msgs/UInt16, décimas de V).
Dependencia: paho-mqtt (apt python3-paho-mqtt 1.6 o pip paho-mqtt 2.x; funciona con los dos).
"""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import paho.mqtt.client as mqtt
import rclpy
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from geometry_msgs.msg import PoseStamped
from sensor_msgs.msg import CompressedImage, Imu
from std_msgs.msg import Bool, String, UInt16

from .core.puente import LogicaPuente, SondaEnlace


def _cliente_mqtt(identificador):
    try:                                              # paho 2.x
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=identificador)
    except AttributeError:                            # paho 1.x (apt de Ubuntu 22.04)
        return mqtt.Client(client_id=identificador)


def _fallo(rc):
    falla = getattr(rc, "is_failure", None)
    return bool(falla) if falla is not None else rc != 0


class PuenteWeb(Node):
    def __init__(self):
        super().__init__("puente_web")
        self.declare_parameters("", [
            ("equipo", 5), ("broker", "192.168.50.10"), ("puerto_mqtt", 1883), ("usuario", ""),
            ("puerto_http", 8080), ("token_http", ""), ("hz_telemetria", 5.0), ("hz_sonda", 5.0),
            ("ack_max", 1.0), ("leer_turno_estacion", False), ("sin_mqtt", False),
            ("topico_imu", "/imu"), ("topico_bateria", "/battery"), ("topico_odom", "/odom"),
        ])
        gp = lambda n: self.get_parameter(n).value
        self.equipo = gp("equipo")
        self.lock = threading.Lock()
        self.L = LogicaPuente(self.equipo, ack_max=gp("ack_max"), leer_turno_estacion=gp("leer_turno_estacion"),
                              modo="banco" if gp("sin_mqtt") else "carrera")
        self.velocidad = None
        self.token = gp("token_http")
        self.sin_mqtt = bool(gp("sin_mqtt"))

        self.pub = {t: self.create_publisher(String, t, 10) for t in (
            "/granprix/estado", "/granprix/turno", "/granprix/bandera", "/estacion/estado",
            "/estacion/resultado", "/estacion/turno", "/granprix/orden")}
        self.pub_enlace = self.create_publisher(Bool, "/granprix/enlace", 10)
        for canal, topico in (("solicitud", "/estacion/solicitud"), ("evento", "/carrito/evento"),
                              ("vuelta", "/carrito/vuelta")):
            self.create_subscription(String, topico, lambda m, c=canal: self.hacia_broker(c, m.data), 10)
        self.create_subscription(String, "/carrito/estado", self.on_estado_piloto, 10)
        self.create_subscription(Odometry, self.get_parameter("topico_odom").value, self.on_odom, 10)
        self.foto, self.t_foto = None, 0.0               # video del tablero (no pasa por MQTT)
        self.create_subscription(CompressedImage, "/camara/image/compressed", self.on_camara, qos_profile_sensor_data)
        # solo para el tablero
        con_lock = lambda f: (lambda m: self._con_lock(f, m))
        self.create_subscription(String, "/carrito/pit", con_lock(lambda m, t: self.L.pit(m.data)), 20)
        self.create_subscription(String, "/vigilante/estado", con_lock(lambda m, t: self.L.vigilante(m.data)), 10)
        self.create_subscription(String, "/tag/estado", con_lock(lambda m, t: self.L.estado_vision(m.data, t)), 10)
        self.create_subscription(PoseStamped, "/tag/pose", con_lock(
            lambda m, t: self.L.tag(m.header.stamp.sec + m.header.stamp.nanosec * 1e-9, t)), qos_profile_sensor_data)
        self.create_subscription(Imu, gp("topico_imu"), con_lock(lambda m, t: self.L.muestra("imu", t)),
                                 qos_profile_sensor_data)
        self.create_subscription(UInt16, gp("topico_bateria"), con_lock(lambda m, t: self.L.bateria(m.data)), 10)

        if self.sin_mqtt:
            # con el banco: Race Control y estaciones simuladas llegan por ROS
            for topico in ("/granprix/estado", "/granprix/turno", "/granprix/bandera",
                           "/estacion/estado", "/estacion/resultado"):
                self.create_subscription(String, topico, con_lock(
                    lambda m, t, tp=topico: self.L.desde_ros(tp, m.data, t)), 10)
            self.mqtt = None
            self._http()
            self.get_logger().info(f"puente eq{self.equipo:02d} SIN MQTT: solo tablero en :{gp('puerto_http')}")
            return

        # MQTT
        self.sondas = SondaEnlace()                      # solo la tocan los timers de ROS
        self.mqtt = _cliente_mqtt(f"carrito{self.equipo:02d}")
        usuario = gp("usuario") or f"carrito{self.equipo:02d}"
        self.mqtt.username_pw_set(usuario, os.environ.get("GRANPRIX_MQTT_CLAVE"))
        t, p, q, r = self.L.will()
        self.mqtt.will_set(t, p, qos=q, retain=r)
        self.mqtt.on_connect = self.on_connect
        self.mqtt.on_disconnect = self.on_disconnect
        self.mqtt.on_message = self.on_message
        self.mqtt.reconnect_delay_set(0.5, 2.0)
        self.mqtt.connect_async(gp("broker"), gp("puerto_mqtt"), keepalive=5)
        self.mqtt.loop_start()

        self.create_timer(0.1, self.latido_enlace)
        self.create_timer(1.0 / gp("hz_sonda"), self.sonda)
        self.create_timer(1.0 / gp("hz_telemetria"), self.telemetria)
        self.enlace_prev = None

        self._http()
        self.get_logger().info(f"puente eq{self.equipo:02d}: broker {gp('broker')}:{gp('puerto_mqtt')} "
                               f"usuario {usuario}, tablero en :{gp('puerto_http')}")

    def _http(self):
        self.http = ThreadingHTTPServer(("0.0.0.0", self.get_parameter("puerto_http").value), self._manejador())
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def _con_lock(self, f, msg):
        with self.lock:
            f(msg, time.time())

    # ------------------------------------------------------------ MQTT
    def _publicar(self, salidas):
        if self.mqtt is None:
            return
        for topico, payload, qos, retenido in salidas:
            self.mqtt.publish(topico, payload, qos=qos, retain=retenido)

    def on_connect(self, cliente, _u, _flags, rc, *_):
        if _fallo(rc):
            self.get_logger().error(f"broker rechazó la conexión: {rc}")
            return
        with self.lock:
            salidas = self.L.al_conectar(time.time())
            subs = self.L.suscripciones()
        cliente.subscribe(subs)
        self._publicar(salidas)
        self.get_logger().info("conectado al broker")

    def on_disconnect(self, _c, _u, *args):
        with self.lock:
            self.L.al_desconectar()
        self.get_logger().warn(f"desconectado del broker ({args[-2] if len(args) >= 2 else args})")

    def on_message(self, _c, _u, m):
        with self.lock:
            salidas = self.L.entrante(m.topic, m.payload)
        for topico, data in salidas:
            self.pub[topico].publish(String(data=data))

    # ------------------------------------------------------------ ROS
    def hacia_broker(self, canal, data):
        with self.lock:
            salidas = self.L.saliente(canal, data)
        if self.mqtt is None:
            return
        if not salidas:
            self.get_logger().warn(f"{canal} descartado (equipo o dock inválido): {data[:120]}")
        self._publicar(salidas)

    def on_estado_piloto(self, msg):
        with self.lock:
            self.L.estado_piloto(msg.data, time.time())

    def on_odom(self, msg):
        self.velocidad = round(msg.twist.twist.linear.x, 3)
        with self.lock:
            self.L.odometria(msg.twist.twist.linear.x, msg.twist.twist.angular.z, time.time())

    def latido_enlace(self):
        contesto = self.sondas.confirmada()              # PUBACK del broker a una sonda
        with self.lock:
            if contesto:
                self.L.ack(time.time())
            ok = self.L.enlace_ok(time.time())
        self.pub_enlace.publish(Bool(data=ok))
        if ok != self.enlace_prev:
            # en líneas separadas: rclpy lanza ValueError si una misma línea cambia de severidad, y eso
            # mataba el puente la primera vez que se perdía el enlace (10 dic)
            if ok:
                self.get_logger().info("enlace OK")
            else:
                self.get_logger().warn("enlace PERDIDO")
            self.enlace_prev = ok

    def sonda(self):
        if self.L.conectado:
            topico, payload, qos, retenido = self.L.sonda(time.time())
            self.sondas.enviada(self.mqtt.publish(topico, payload, qos=qos, retain=retenido))

    def telemetria(self):
        if self.L.conectado:
            with self.lock:
                salida = self.L.telemetria(time.time(), velocidad=self.velocidad)
            self._publicar([salida])

    def comando(self, cmd, subtipo):
        with self.lock:
            ros, salidas = self.L.comando(cmd, time.time(), subtipo)
        for topico, data in ros:
            self.pub[topico].publish(String(data=data))
        self._publicar(salidas)
        self.get_logger().info(f"tablero: {cmd}" + (f" ({subtipo})" if cmd == "declarar" else ""))

    # ------------------------------------------------------------ HTTP
    def _manejador(self):
        nodo = self
        try:
            from ament_index_python.packages import get_package_share_directory
            index = os.path.join(get_package_share_directory("capytown_carrito"), "web", "index.html")
        except Exception:                             # corriendo desde el código fuente
            index = os.path.join(os.path.dirname(__file__), "..", "web", "index.html")

        class Manejador(BaseHTTPRequestHandler):
            def _responder(self, codigo, cuerpo, tipo="application/json"):
                datos = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", tipo)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

            def do_GET(self):
                if self.path == "/api/estado":
                    with nodo.lock:
                        self._responder(200, nodo.L.tablero(time.time()))
                elif self.path.split("?")[0] == "/api/camara.jpg":
                    foto = nodo.foto if time.time() - nodo.t_foto < 2.0 else None
                    if foto:
                        self._responder(200, foto, "image/jpeg")
                    else:
                        self._responder(404, {"error": "sin video"})
                elif self.path in ("/", "/index.html"):
                    with open(index, "rb") as f:
                        self._responder(200, f.read(), "text/html; charset=utf-8")
                else:
                    self._responder(404, {"error": "no existe"})

            def do_POST(self):
                if self.path != "/api/comando":
                    return self._responder(404, {"error": "no existe"})
                if nodo.token and self.headers.get("X-Token") != nodo.token:
                    return self._responder(403, {"error": "token"})
                try:
                    largo = int(self.headers.get("Content-Length", 0))
                    pedido = json.loads(self.rfile.read(largo) or b"{}")
                    nodo.comando(pedido.get("cmd"), pedido.get("subtipo", "web"))
                except (ValueError, TypeError) as e:
                    return self._responder(400, {"error": str(e)})
                self._responder(200, {"ok": True})

            def log_message(self, *_):
                pass

        return Manejador

    def on_camara(self, msg):
        self.foto, self.t_foto = bytes(msg.data), time.time()
        with self.lock:
            self.L.muestra("video", self.t_foto)

    def cerrar(self):
        self.http.shutdown()
        if self.mqtt is not None:
            self.mqtt.loop_stop()
            self.mqtt.disconnect()


def main(args=None):
    rclpy.init(args=args)
    node = PuenteWeb()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.cerrar()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
