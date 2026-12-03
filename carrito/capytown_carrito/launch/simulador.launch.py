"""El piloto del carrito en el simulador Yahboom de V2.5 (RViz), sin cámara: los tags salen de
`tags_virtuales` (V2.5) y el adaptador los pasa a /tag/pose.

Antes, en otras terminales (guía 03 de V2.5): el simulador `yahboomcar_sim` y
`python3 -m carrito.tags_virtuales --ros` (renderizador + detector). NO correr `tanda_vision`.

Sin MQTT (estaciones y Race Control simulados por `banco`):
    ros2 launch capytown_carrito simulador.launch.py
Con MQTT (broker + Race Control + estaciones virtuales, guía 04 de V2.5):
    ros2 launch capytown_carrito simulador.launch.py mqtt:=true broker:=127.0.0.1
Luego:
    ros2 topic pub --once /granprix/orden std_msgs/String "{data: iniciar}"
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition, UnlessCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    cfg = os.path.join(get_package_share_directory("capytown_carrito"), "config", "carrito.yaml")
    mqtt = LaunchConfiguration("mqtt")
    args = [DeclareLaunchArgument("mqtt", default_value="false"),
            DeclareLaunchArgument("broker", default_value="127.0.0.1"),
            DeclareLaunchArgument("k_rumbo", default_value="2.0"),
            DeclareLaunchArgument("t_cambio", default_value="5.0")]
    pkg = "capytown_carrito"
    nodos = [
        Node(package=pkg, executable="adaptador_sim", name="adaptador_sim", output="screen"),
        Node(package=pkg, executable="piloto", name="piloto", output="screen",
             parameters=[cfg, {"topico_imu": "/imu/data_raw", "k_rumbo": LaunchConfiguration("k_rumbo")}]),
        Node(package=pkg, executable="vigilante", name="vigilante", output="screen", parameters=[cfg]),
        Node(package=pkg, executable="banco", name="banco", output="screen", condition=UnlessCondition(mqtt),
             parameters=[{"t_cambio": LaunchConfiguration("t_cambio")}]),
        Node(package=pkg, executable="puente_web", name="puente_web", output="screen", condition=IfCondition(mqtt),
             parameters=[cfg, {"broker": LaunchConfiguration("broker")}]),
    ]
    return LaunchDescription([*args, *nodos])
