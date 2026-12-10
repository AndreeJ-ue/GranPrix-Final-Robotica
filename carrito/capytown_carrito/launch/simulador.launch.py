"""El piloto del carrito en el simulador Yahboom (RViz), sin cámara ni hardware.

Igual que en el carrito real, el piloto lee la odometría de /odom_eq05 y el tag de /tag/pose. Aquí
los dan `relevo_odom` (desde el /odom del simulador, con fallas a pedido) y `adaptador_sim` (desde
los tags virtuales de V2.5). Guía completa: docs/wsl/simon_simulador.md.

Antes, en otras terminales:
    ros2 launch yahboomcar_sim sim.launch.py world:=arena_rc1 noise:=medium autopilot:=false start:=1.0,1.0,-1.570796
    cd v25 && python3 -m carrito.tags_virtuales --simulacion
Luego:
    ros2 launch capytown_carrito simulador.launch.py vueltas:=1
    ros2 topic pub --once /granprix/orden std_msgs/String "{data: iniciar}"
Fallas:
    ros2 param set /relevo_odom modo congelar        # cortar | saltar | normal
    ros2 param set /adaptador_sim ocultar 2          # 0 = se ven todos, -1 = ninguno
    ros2 param set /banco bandera roja               # verde
Con MQTT (broker + Race Control + estaciones aparte): mqtt:=true broker:=127.0.0.1
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition, UnlessCondition
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    cfg = os.path.join(get_package_share_directory("capytown_carrito"), "config", "carrito.yaml")
    lc = LaunchConfiguration
    mqtt = lc("mqtt")
    args = [DeclareLaunchArgument("mqtt", default_value="false"),
            DeclareLaunchArgument("broker", default_value="127.0.0.1"),
            DeclareLaunchArgument("vueltas", default_value="1"),
            DeclareLaunchArgument("t_cambio", default_value="5.0"),
            DeclareLaunchArgument("tablero", default_value="true")]
    pkg = "capytown_carrito"
    nodos = [
        Node(package=pkg, executable="relevo_odom", name="relevo_odom", output="screen"),
        Node(package=pkg, executable="adaptador_sim", name="adaptador_sim", output="screen"),
        Node(package=pkg, executable="piloto", name="piloto", output="screen",
             parameters=[cfg, {"vueltas": ParameterValue(lc("vueltas"), value_type=int)}]),
        Node(package=pkg, executable="vigilante", name="vigilante", output="screen", parameters=[cfg]),
        Node(package=pkg, executable="banco", name="banco", output="screen", condition=UnlessCondition(mqtt),
             parameters=[{"t_cambio": lc("t_cambio")}]),
        # con MQTT: el puente real hacia el broker; sin MQTT: solo el tablero (como en banco.launch.py)
        Node(package=pkg, executable="puente_web", name="puente_web", output="screen", condition=IfCondition(mqtt),
             parameters=[cfg, {"broker": lc("broker")}]),
        Node(package=pkg, executable="puente_web", name="puente_web", output="screen",
             condition=IfCondition(PythonExpression(["'", lc("tablero"), "' == 'true' and '", mqtt, "' != 'true'"])),
             parameters=[cfg, {"sin_mqtt": True}]),
    ]
    return LaunchDescription([*args, *nodos])
