"""Vueltas reales sin Race Control ni brazos (fases 2 y 3): visión, piloto, vigilante y banco.

Requiere el bringup del robot (/odom). Poner el carrito en la cruz de E1, luego:
    ros2 launch capytown_carrito banco.launch.py calibracion:=/root/yahboomcar_ws/eq05/config/vision.yaml
    ros2 topic pub --once /granprix/orden std_msgs/String "{data: iniciar}"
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


def generate_launch_description():
    cfg = os.path.join(get_package_share_directory("capytown_carrito"), "config", "carrito.yaml")
    args = [DeclareLaunchArgument("calibracion", default_value=""),
            DeclareLaunchArgument("t_cambio", default_value="5.0"),
            DeclareLaunchArgument("tablero", default_value="true")]
    nodos = [
        Node(package="capytown_carrito", executable="vision_tag", name="vision_tag", output="screen",
             parameters=[cfg, {"calibracion": LaunchConfiguration("calibracion"), "solo_cerca": True}]),
        Node(package="capytown_carrito", executable="piloto", name="piloto", output="screen", parameters=[cfg]),
        Node(package="capytown_carrito", executable="vigilante", name="vigilante", output="screen", parameters=[cfg]),
        Node(package="capytown_carrito", executable="banco", name="banco", output="screen",
             parameters=[{"t_cambio": LaunchConfiguration("t_cambio")}]),
        Node(package="capytown_carrito", executable="puente_web", name="puente_web", output="screen",
             parameters=[cfg, {"sin_mqtt": True}], condition=IfCondition(LaunchConfiguration("tablero"))),
    ]
    return LaunchDescription([*args, *nodos])
