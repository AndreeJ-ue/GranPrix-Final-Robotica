#!/usr/bin/env bash
# Revisa el carrito antes de moverlo. En ros2_dev, con el bringup corriendo:
#   bash /root/yahboomcar_ws/eq05/verificar_eq05.sh
source /root/yahboomcar_ws/eq05/entorno.sh
export ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-20}
ok() { echo "  OK   $*"; }
mal() { echo "  FALLA $*"; }

echo "== paquete y dependencias (ROS_DOMAIN_ID=$ROS_DOMAIN_ID)"
ros2 pkg executables capytown_carrito | sed 's/^/  /'
python3 -c 'import paho.mqtt, cv2, yaml, numpy; print("  paho", paho.mqtt.__version__, "| opencv", cv2.__version__)' || mal "falta una librería"

echo "== tópicos del bringup"
T=$(ros2 topic list)
echo "$T" | grep -q '^/odom$' && ok "/odom" || mal "/odom no existe: ¿corre el bringup?"
IMU=$(echo "$T" | grep -i imu | tr '\n' ' ')
[ -n "$IMU" ] && ok "IMU: $IMU  (el piloto usa topico_imu, por defecto /imu)" || mal "no hay tópico de IMU"
for t in /odom /imu; do
  if echo "$T" | grep -q "^$t\$"; then
    HZ=$(timeout 4 ros2 topic hz "$t" 2>/dev/null | grep -m1 'average rate' | awk '{print $3}')
    [ -n "$HZ" ] && ok "$t a $HZ Hz" || mal "$t no publica"
  fi
done
echo "$T" | grep -q '^/imu$' && timeout 3 ros2 topic echo /imu --once --field angular_velocity 2>/dev/null | sed 's/^/  /'

echo "== cámara"
ls /dev/video* 2>/dev/null | sed 's/^/  /' || mal "no hay /dev/video*"
fuser /dev/video0 >/dev/null 2>&1 && mal "/dev/video0 ocupada por otro proceso (cerrarlo antes de vision_tag)" || ok "/dev/video0 libre"

echo "== calibración de visión"
[ -f "$EQ05/config/vision.yaml" ] && ok "$EQ05/config/vision.yaml" || mal "falta $EQ05/config/vision.yaml (fase 1)"

echo "== otros publicando /cmd_vel (deberían ser 0 antes de lanzar lo nuestro)"
ros2 topic info /cmd_vel -v 2>/dev/null | grep -E 'Publisher count|Node name' | sed 's/^/  /'
echo "  si aparecen tablero/pit_real: en el host, bash /home/pi/yahboomcar_ws/eq05/liberar_eq05.sh"

echo "== publicadores de /odom (más de 1 = dos bringups a la vez)"
ros2 topic info /odom 2>/dev/null | grep -i 'publisher count' | sed 's/^/  /'

echo "== hora (UTC): debe coincidir con la laptop; Race Control compara los ts del carrito y de las estaciones"
date -u '+  %Y-%m-%d %H:%M:%S UTC'
