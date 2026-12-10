"""Vueltas reales sin Race Control ni brazos (fases 2 y 3): visión, piloto, vigilante y banco.

Requiere el bringup del robot (/odom). Poner el carrito en la cruz de E1, luego:
    ros2 launch capytown_carrito banco.launch.py calibracion:=/root/yahboomcar_ws/eq05/config/vision.yaml
    ros2 topic pub --once /granprix/orden std_msgs/String "{data: iniciar}"
Una vuelta: vueltas:=1. La visión mide siempre (solo_cerca false) y dibuja el tag en el video.
Odometría: lanza su propio odom_corrector a /odom_eq05 (corrector:=false si ya corre uno a ese tópico).
E-stop: ros2 topic pub --once /granprix/orden std_msgs/String "{data: estop}"  (o Ctrl+C)
Tablero de pits en http://IP_DEL_CARRITO:8080 (puente_web sin MQTT). Sin tablero: tablero:=false
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


WHEEL_PARAMS = os.path.join(get_package_share_directory("capytown_carrito"), "config", "ruedas.yaml")


def generate_launch_description():
    cfg = os.path.join(get_package_share_directory("capytown_carrito"), "config", "carrito.yaml")
    args = [DeclareLaunchArgument("calibracion", default_value=""),
            DeclareLaunchArgument("t_cambio", default_value="5.0"),
            DeclareLaunchArgument("vueltas", default_value="4"),
            DeclareLaunchArgument("tablero", default_value="true"),
            DeclareLaunchArgument("corrector", default_value="true"),
            DeclareLaunchArgument("wheel_params", default_value=WHEEL_PARAMS)]
    nodos = [
        # odometría propia: odom_corrector (RC-0) de /odom_raw a /odom_eq05, sin TF. El /odom del
        # bringup de Yahboom es un EKF con la IMU muerta (giróscopo en 0) y no ve los giros.
        Node(package="capytown_esan", executable="odom_corrector", name="odom_corrector_eq05", output="screen",
             parameters=[LaunchConfiguration("wheel_params"), {"output_topic": "/odom_eq05", "publish_tf": False}],
             condition=IfCondition(LaunchConfiguration("corrector"))),
        Node(package="capytown_carrito", executable="vision_tag", name="vision_tag", output="screen",
             parameters=[cfg, {"calibracion": LaunchConfiguration("calibracion"), "solo_cerca": False}]),
        # vueltas:=1 para probar una sola vuelta (Simón, 7 dic)
        Node(package="capytown_carrito", executable="piloto", name="piloto", output="screen",
             parameters=[cfg, {"vueltas": ParameterValue(LaunchConfiguration("vueltas"), value_type=int)}]),
        Node(package="capytown_carrito", executable="vigilante", name="vigilante", output="screen", parameters=[cfg]),
        Node(package="capytown_carrito", executable="banco", name="banco", output="screen",
             parameters=[{"t_cambio": LaunchConfiguration("t_cambio")}]),
        Node(package="capytown_carrito", executable="puente_web", name="puente_web", output="screen",
             parameters=[cfg, {"sin_mqtt": True}], condition=IfCondition(LaunchConfiguration("tablero"))),
    ]
    return LaunchDescription([*args, *nodos])
