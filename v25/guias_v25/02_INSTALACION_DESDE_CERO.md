# 02 — Instalación y reconstrucción en otra PC

## Requisitos previos

Windows 10/11 con WSL 2 y WSLg para RViz (o Ubuntu 22.04 nativo), virtualización activa, conexión a Internet para instalar paquetes, espacio libre suficiente para ROS y compilar, navegador y editor. Se recomienda 8 GB de RAM o más. No se requiere el carrito ni JetCobot. En Linux nativo omitir PowerShell.

Versiones: Ubuntu 22.04, ROS 2 Humble desktop, Python 3.10 del sistema, NumPy 1.21.5 de Ubuntu, opencv-contrib-python 4.10.0.84, paho-mqtt 2.1.0; Mosquitto y clientes; Python 3.12 para Race Control. Las versiones Python de carrito provienen de `requirements_entorno.txt` del ZIP. No instalar ese freeze entero: contiene paquetes de ROS/Ubuntu y rutas absolutas editables de otra PC.

## 1. PowerShell — WSL (solo si no está instalado)

```powershell
wsl --list --verbose
```

Si Ubuntu 22.04 no existe, PowerShell administrador solo para instalar:

```powershell
wsl --install -d Ubuntu-22.04
```

Reiniciar Windows si se solicita, abrir Ubuntu y crear usuario/contraseña. Luego PowerShell normal:

```powershell
wsl -d Ubuntu-22.04
```

Dentro de Ubuntu:

```bash
lsb_release -a
python3 --version
sudo apt update
sudo apt install -y curl ca-certificates git unzip zip build-essential python3-venv python3-pip python3-numpy python3-yaml mosquitto mosquitto-clients
```

## 2. Extraer el ZIP a Linux (Terminal 2)

Guardar `GranPrix_CapyTown_Avance_V24.zip` en `C:\ROBOTICA` (crear la carpeta si no existe). Si se guardó en Downloads, sustituir la ruta por la real. Comprobar primero:

```bash
ls -lh /mnt/c/ROBOTICA/GranPrix_CapyTown_Avance_V24.zip
unzip -t /mnt/c/ROBOTICA/GranPrix_CapyTown_Avance_V24.zip | tail -1
ls -ld ~/robotica
```

Si `~/robotica` no existe, extraer así. Si ya existe, no mezclar archivos; extraer en otra ubicación y revisar antes de mover.

```bash
unzip -n /mnt/c/ROBOTICA/GranPrix_CapyTown_Avance_V24.zip -d "$HOME"
cd ~/robotica
ls -lh
```

No ejecutar el proyecto desde `/mnt/c`: las compilaciones y symlinks funcionan mejor dentro del sistema Linux. Copiar las guías Markdown al directorio del proyecto o conservarlas junto al ZIP.

## 3. Instalar ROS 2 Humble (solo si falta)

Comprobar primero:

```bash
test -f /opt/ros/humble/setup.bash && echo 'ROS Humble instalado'
```

Si no existe, seguir el procedimiento de repositorio APT de Ubuntu 22.04. Referencia oficial: https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html . En esta sesión el sitio directo bloqueó la lectura automatizada; verificar los pasos vigentes si cambia el repositorio.

```bash
sudo apt install -y locales software-properties-common curl
sudo locale-gen en_US en_US.UTF-8
sudo update-locale LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
export LANG=en_US.UTF-8
sudo add-apt-repository -y universe
```

Configurar la fuente ROS APT solo si no está configurada; descargar el paquete publicado por el proyecto oficial para Jammy (requiere acceso a GitHub):

```bash
ROS_APT_SOURCE_VERSION=$(curl -fsSL https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest | python3 -c 'import json,sys; print(json.load(sys.stdin)["tag_name"])')
echo "$ROS_APT_SOURCE_VERSION"
# Si la versión está vacía, no continuar con la descarga.
curl -fL -o /tmp/ros2-apt-source.deb "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.jammy_all.deb"
sudo dpkg -i /tmp/ros2-apt-source.deb
sudo apt update
sudo apt install -y ros-humble-desktop ros-dev-tools
```

Si ya hay otra fuente ROS, no duplicarla. Revisar posibles errores apt antes de seguir. Luego:

```bash
source /opt/ros/humble/setup.bash
echo "$ROS_DISTRO"
ros2 pkg prefix rviz2
python3 -c 'import rclpy; print("rclpy OK")'
```

WSLg: si RViz no abre, ejecutar `wsl --update` desde PowerShell y revisar `echo $DISPLAY` y `echo $WAYLAND_DISPLAY` en Ubuntu. Para diagnóstico sin interfaz gráfica se puede lanzar `rviz:=false`.

## 4. Reconstruir el simulador (Terminal 2)

El ZIP excluye `build/`, `install/`, `log/`. Solo compilar los dos paquetes necesarios; no todo el stack del carrito físico. El código de `yahboomcar_sim/package.xml` y su launch requieren los paquetes siguientes:

```bash
source /opt/ros/humble/setup.bash
sudo apt install -y ros-humble-xacro ros-humble-robot-state-publisher ros-humble-joint-state-publisher ros-humble-rviz2 ros-humble-teleop-twist-keyboard python3-colcon-common-extensions
cd ~/robotica/microrospi5pc/yahboomcar_ws
colcon list | grep -E '^yahboomcar_(description|sim)[[:space:]]'
colcon build --symlink-install --packages-select yahboomcar_description yahboomcar_sim
source install/setup.bash
ros2 pkg prefix yahboomcar_sim
ros2 launch yahboomcar_sim sim.launch.py --show-args
```

Si falta una dependencia, revisar `src/yahboomcar_sim/package.xml` y el error de colcon; instalar solo lo necesario. En la primera compilación no activar el venv de Race Control. Si una compilación antigua contiene rutas de otro usuario, respaldar y mover sus carpetas generadas antes de recompilar; no borrar `src/`.

## 5. Crear entorno del carrito (Terminal 2)

```bash
cd ~/robotica/capytown_final
source /opt/ros/humble/setup.bash
source ~/robotica/microrospi5pc/yahboomcar_ws/install/setup.bash
/usr/bin/python3 -m venv --system-site-packages .venv
source .venv/bin/activate
python --version
python -m pip install 'opencv-contrib-python==4.10.0.84' 'paho-mqtt==2.1.0' 'numpy==1.21.5'
python -c 'import cv2,numpy,rclpy,paho.mqtt.client; print(cv2.__version__,numpy.__version__); print("ArUco:",hasattr(cv2,"aruco"))'
python -m carrito.tanda_vision --help
python -m unittest discover -s pruebas -v
```

Esperado Python 3.10, OpenCV 4.10.0, ArUco True, `--recalibrar`, `--guiado`, 182 pruebas OK. No instalar `opencv-python` adicional junto a contrib. No usar `sudo pip`. Si ya hay `.venv` válido, no recrearlo. Si NumPy o ROS fallan, revisar `which python`, `python -m pip show numpy opencv-contrib-python` y no actualizar NumPy a 2.x a ciegas (compatibilidad ROS/cv_bridge).

## 6. Race Control

Instalarlo en una terminal separada siguiendo [04_RACE_CONTROL_Y_MQTT.md](04_RACE_CONTROL_Y_MQTT.md). No compartir venv entre ROS y Race Control. No hace falta para reproducir V2.4.

## 7. Herramientas adicionales para la fase final

No son necesarias para el primer arranque. Cuando se trabaje seguridad y evidencias:

```bash
sudo apt install -y ros-humble-twist-mux ros-humble-rosbag2 ffmpeg
```

Confirmar disponibilidad en apt y arquitectura de la plantilla oficial; no instalar MoveIt 2 hasta iniciar la fase JetCobot si solo se trabaja el carrito. Para el dispositivo físico confirmar la distribución ROS de su imagen con el profesor.


## Actualización de traspaso — 2026-12-02

La ruta de Diego es `~/capytown_v24/robotica/capytown_final`; usar el entorno Python 3.10 existente. Para reproducción IPC no se requiere broker ni ROS. Para transporte MQTT local se necesita Paho 2.x y broker local 18883. No activar equipos físicos.
