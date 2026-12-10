"""La tanda real: carrito con MQTT (Race Control y estaciones de verdad).

Requiere el bringup del robot (/odom_raw del ESP32). El /odom del bringup NO se usa: este launch
levanta su propio odom_corrector a /odom_eq05 (ver banco.launch.py).

    ros2 launch capytown_carrito carrera.launch.py broker:=192.168.50.10
    ros2 launch capytown_carrito carrera.launch.py broker:=IP_DE_LA_LAPTOP     # broker propio

La clave del broker del curso (si la hay) va en la variable GRANPRIX_MQTT_CLAVE, nunca aquí.
Tablero en http://IP_DEL_CARRITO:8080. Bag en $EQ05/logs/tanda_<fecha>.
"""
import os
import time

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

WHEEL_PARAMS = os.path.join(get_package_share_directory("capytown_carrito"), "config", "ruedas.yaml")
LOGS = os.environ.get("EQ05", "/root/yahboomcar_ws/eq05") + "/logs"
BAG_TOPICS = ["/odom_eq05", "/odom_raw", "/cmd_vel", "/cmd_vel_auto", "/tag/pose", "/tag/estado",
              "/pit/medicion", "/pit/calibracion", "/carrito/estado", "/carrito/pit", "/carrito/vuelta",
              "/vigilante/estado", "/granprix/enlace", "/granprix/estado", "/granprix/turno",
              "/granprix/bandera", "/granprix/orden", "/estacion/solicitud", "/estacion/estado",
              "/estacion/resultado", "/battery"]


def generate_launch_description():
    cfg = os.path.join(get_package_share_directory("capytown_carrito"), "config", "carrito.yaml")
    args = [DeclareLaunchArgument("broker", default_value="192.168.50.10"),
            DeclareLaunchArgument("puerto_mqtt", default_value="1883"),
            DeclareLaunchArgument("vueltas", default_value="4"),
            DeclareLaunchArgument("corrector", default_value="true"),
            DeclareLaunchArgument("bag", default_value="true")]
    lc = LaunchConfiguration
    nodos = [
        Node(package="capytown_esan", executable="odom_corrector", name="odom_corrector_eq05", output="screen",
             parameters=[WHEEL_PARAMS, {"output_topic": "/odom_eq05", "publish_tf": False}],
             condition=IfCondition(lc("corrector"))),
        Node(package="capytown_carrito", executable="vigilante", name="vigilante", parameters=[cfg], output="screen"),
        Node(package="capytown_carrito", executable="puente_web", name="puente_web", output="screen",
             parameters=[cfg, {"broker": lc("broker"),
                               "puerto_mqtt": ParameterValue(lc("puerto_mqtt"), value_type=int)}]),
        Node(package="capytown_carrito", executable="vision_tag", name="vision_tag", output="screen",
             parameters=[cfg, {"solo_cerca": False}]),
        Node(package="capytown_carrito", executable="piloto", name="piloto", output="screen",
             parameters=[cfg, {"vueltas": ParameterValue(lc("vueltas"), value_type=int)}]),
        ExecuteProcess(cmd=["ros2", "bag", "record", "-o", f"{LOGS}/tanda_{time.strftime('%Y%m%d_%H%M%S')}",
                            *BAG_TOPICS], output="screen", condition=IfCondition(lc("bag"))),
    ]
    return LaunchDescription([*args, *nodos])
