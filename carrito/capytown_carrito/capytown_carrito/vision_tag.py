#!/usr/bin/env python3
"""vision_tag: dueño de la cámara. AprilTag 36h11 (6 cm, ID = estación) -> pose en el dock.

Equivale a `camara_apriltag` de la plantilla del curso. La geometría vive en core/vision.py, la
captura en core/captura.py y la calibración en config/vision.yaml (calibrar_vision.py).

Fuente (parámetro `fuente`):
  "camara"  abre /dev/video0 directo a 1280x720 MJPG (como el código de Yahboom). Por defecto.
  "topico"  lee sensor_msgs/Image de `imagen` (para reproducir un bag o usar usb_cam).

Publica
  /tag/pose                   PoseStamped, frame_id "dockN": position.x = dx, position.y = dy (m),
                              orientation = giro dth en z. Una lectura por cuadro medido.
  /tag/estado                 String JSON: id, err_px, ms, fps de cámara, descartes
  /camara/image/compressed    CompressedImage JPEG reducido (854x480, `video_fps`) para el video
                              por vuelta y el tablero. Solo con fuente "camara".
Suscribe
  /tag/activar                Bool: con solo_cerca=true, mide solo mientras el piloto lo pida.

El piloto toma la mediana de varias lecturas con el carrito quieto (core.vision.promediar).
"""
import json
import math
import time

import cv2
import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import CameraInfo, CompressedImage, Image
from std_msgs.msg import Bool, String

from .core import config_vision as cv
from .core.captura import Captura, jpeg_reducido
from .core.vision import Camara, detectar
import numpy as np


def _vision_yaml_instalado():
    try:
        from pathlib import Path

        from ament_index_python.packages import get_package_share_directory
        ruta = Path(get_package_share_directory("capytown_carrito")) / "config" / "vision.yaml"
        return str(ruta) if ruta.exists() else None
    except Exception:
        return None


class VisionTag(Node):
    def __init__(self):
        super().__init__("vision_tag")
        self.declare_parameters("", [
            ("calibracion", ""), ("fuente", "camara"), ("dispositivo", "/dev/video0"),
            ("ancho", 1280), ("alto", 720), ("fps", 30),
            ("imagen", "/image_raw"), ("camera_info", "/camera_info"),
            ("hz_medicion", 15.0), ("solo_cerca", False),
            ("publicar_video", True), ("video_fps", 15.0), ("video_ancho", 854), ("video_alto", 480),
        ])
        gp = lambda n: self.get_parameter(n).value
        ruta = gp("calibracion") or _vision_yaml_instalado()
        self.cfg = cv.cargar(ruta)
        self.activo = not gp("solo_cerca")
        self.medidores = None
        self.cam_info = None
        self.descartes = 0
        self.ultimo_n = 0
        self.t_video = 0.0
        self.video = (gp("publicar_video"), 1.0 / max(1.0, gp("video_fps")), gp("video_ancho"), gp("video_alto"))

        self.pub = self.create_publisher(PoseStamped, "/tag/pose", 10)
        self.pub_estado = self.create_publisher(String, "/tag/estado", 10)
        self.pub_video = self.create_publisher(CompressedImage, "/camara/image/compressed", qos_profile_sensor_data)
        self.create_subscription(Bool, "/tag/activar", lambda m: setattr(self, "activo", m.data or not gp("solo_cerca")), 10)

        self.captura = None
        if gp("fuente") == "camara":
            disp = gp("dispositivo")
            self.captura = Captura(int(disp) if str(disp).isdigit() else disp, gp("ancho"), gp("alto"), gp("fps")).iniciar()
            self.create_timer(1.0 / max(1.0, gp("hz_medicion")), self.on_timer)
        else:
            self.create_subscription(Image, gp("imagen"), self.on_imagen, qos_profile_sensor_data)
            self.create_subscription(CameraInfo, gp("camera_info"), self.on_info, qos_profile_sensor_data)
        self.get_logger().info(f"vision_tag: fuente {gp('fuente')}, calibración {ruta or 'valores nominales'}")

    # ------------------------------------------------------------ armado

    def on_info(self, msg):
        if self.cam_info is None and any(msg.k):
            self.cam_info = Camara.desde_camera_info(msg.k, msg.d)

    def _armar(self, ancho, alto):
        c = self.cfg.get("camara")
        if c:
            cam = cv.camara(self.cfg)
            if (c.get("ancho"), c.get("alto")) != (ancho, alto):
                self.get_logger().warn(f"la calibración es de {c.get('ancho')}x{c.get('alto')} y llegan {ancho}x{alto}")
        else:
            cam = self.cam_info or cv.camara(self.cfg, ancho, alto)
            self.get_logger().warn("cámara sin calibrar: las poses son aproximadas")
        self.medidores = cv.medidores(self.cfg, cam)

    # ------------------------------------------------------------ fuentes

    def on_timer(self):
        c = self.captura.ultimo(self.ultimo_n)
        if c is None:
            return
        self.ultimo_n = c.n
        det, valido = [], None
        if self.activo:
            gris = cv2.cvtColor(c.imagen, cv2.COLOR_BGR2GRAY)
            det, valido = self._medir(gris, Time(nanoseconds=int(c.t * 1e9)).to_msg())
        if self.video[0] and c.t - self.t_video >= self.video[1]:
            self.t_video = c.t
            m = CompressedImage()
            m.header.stamp = self.get_clock().now().to_msg()
            m.header.frame_id = "camara"
            m.format = "jpeg"
            imagen = c.imagen.copy()
            for ident, esquinas in det:
                pts = np.rint(esquinas).astype(np.int32).reshape(-1, 1, 2)
                color = (55, 210, 80) if ident == valido else (0, 190, 255)
                cv2.polylines(imagen, [pts], True, color, 3, cv2.LINE_AA)
                x, y = pts[:, 0, :].min(axis=0)
                texto = f"ID {ident} | " + ("POSE VALIDA" if ident == valido else "POSE NO VALIDADA")
                cv2.putText(imagen, texto, (max(0, int(x)), max(24, int(y)-8)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.65, color, 2, cv2.LINE_AA)
            m.data = jpeg_reducido(imagen, self.video[2], self.video[3])
            self.pub_video.publish(m)

    def on_imagen(self, msg):
        if not self.activo:
            return
        try:
            gris = cv.imagen_gris(msg.encoding, msg.height, msg.width, msg.step, msg.data)
        except ValueError as e:
            self.get_logger().error(str(e), throttle_duration_sec=5.0)
            return
        self._medir(gris, msg.header.stamp)

    # ------------------------------------------------------------ medición

    def _medir(self, gris, stamp):
        t0 = time.perf_counter()
        if self.medidores is None:
            self._armar(gris.shape[1], gris.shape[0])
        det = detectar(gris)
        medidos = cv.medir_docks(self.medidores, gris, det)
        res = medidos[0] if medidos else None
        ms = (time.perf_counter() - t0) * 1000
        estado = {"ms": round(ms, 1), "descartes": self.descartes,
                  "ids_detectados": [int(i) for i, _ in det]}
        if self.captura is not None:
            estado.update(fps=round(self.captura.fps_medido, 1), fallos_camara=self.captura.fallos)
        if res is None:
            self.descartes += 1
            estado.update(id=None, descartes=self.descartes)
            self.pub_estado.publish(String(data=json.dumps(estado)))
            return det, None
        for n, (px, py, pth), _ in medidos:             # el piloto usa solo el del dock al que va
            out = PoseStamped()
            out.header.stamp = stamp
            out.header.frame_id = f"dock{n}"
            out.pose.position.x, out.pose.position.y = px, py
            out.pose.orientation.z, out.pose.orientation.w = math.sin(pth / 2), math.cos(pth / 2)
            self.pub.publish(out)
        dock, (dx, dy, dth), err = res
        estado.update(id=dock, err_px=round(err, 3), dx_cm=round(dx * 100, 2), dy_cm=round(dy * 100, 2),
                      dth_deg=round(math.degrees(dth), 2))
        self.pub_estado.publish(String(data=json.dumps(estado)))
        return det, dock

    def destroy_node(self):
        if self.captura is not None:
            self.captura.detener()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = VisionTag()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
