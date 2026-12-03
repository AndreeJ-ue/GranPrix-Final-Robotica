"""Solo la visión, para la fase 1. vision_tag abre /dev/video0 directo (no hace falta otro driver).

    ros2 launch capytown_carrito vision.launch.py calibracion:=/root/yahboomcar_ws/eq05/config/vision.yaml
    ros2 topic echo /tag/estado      # dx, dy, dth, err_px, ms por cuadro y fps de la cámara
"""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

ARGS = {"calibracion": "", "fuente": "camara", "dispositivo": "/dev/video0", "imagen": "/image_raw"}


def generate_launch_description():
    args = [DeclareLaunchArgument(k, default_value=v) for k, v in ARGS.items()]
    nodo = Node(package="capytown_carrito", executable="vision_tag", name="vision_tag", output="screen",
                parameters=[{k: LaunchConfiguration(k) for k in ARGS}])
    return LaunchDescription([*args, nodo])
