#!/usr/bin/env python3
"""registro: evidencia de la sección 9 del reto, con la hora común (NTP de Race Control).

  videos/lapNN.mp4      640x480 a 15 fps, vuelta y tiempo superpuestos, un archivo por vuelta
  sensores.csv          t, x, y, th, v, w, ax, ay, az, gx, gy, gz, bateria      (10 Hz)
  vueltas.csv           vuelta, inicio, fin, tiempo, s1, s2, s3, s4, intervenciones, valida
  pits.csv              vuelta, estacion, llegada, t_pit, e_pos_antes, e_ang_antes,
                        e_pos_despues, e_ang_despues, reintentos, cd, ca, pieza
  intervenciones.csv    t, tipo, origen, descripcion
  mensajes.csv          t, direccion, topico, contenido   (lo escribe puente_web)

El bag lo graba launch/carrera.launch.py con `ros2 bag record` (lista de tópicos del reto).
Antes de entregar: python3 vendor/granprix/evaluacion/validador_evidencia.py evidencia/

ESQUELETO (fase 5). Columnas provisionales hasta ver el validador del curso.
"""
import rclpy
from rclpy.node import Node


class Registro(Node):
    def __init__(self):
        super().__init__("registro")
        self.declare_parameters("", [("carpeta", "evidencia"), ("fps", 15)])


def main(args=None):
    rclpy.init(args=args)
    node = Registro()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
