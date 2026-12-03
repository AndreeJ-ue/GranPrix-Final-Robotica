"""Lanza todo el carrito para una tanda. Requiere el bringup del robot ya corriendo (/odom).

    export ROS_DOMAIN_ID=5 ROS_LOCALHOST_ONLY=1
    ros2 launch capytown_carrito carrera.launch.py
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import ExecuteProcess
from launch_ros.actions import Node

BAG_TOPICS = ["/odom", "/cmd_vel", "/tf", "/imu", "/battery_state",
              "/tag/pose", "/pit/medicion", "/pit/calibracion", "/scan"]


def generate_launch_description():
    cfg = os.path.join(get_package_share_directory("capytown_carrito"), "config", "carrito.yaml")
    nodos = [Node(package="capytown_carrito", executable=n, name=n, parameters=[cfg], output="screen")
             for n in ("vigilante", "puente_web", "vision_tag", "piloto", "registro")]
    bag = ExecuteProcess(cmd=["ros2", "bag", "record", "-o", "evidencia/bags/tanda", *BAG_TOPICS],
                         output="screen")
    return LaunchDescription([*nodos, bag])
