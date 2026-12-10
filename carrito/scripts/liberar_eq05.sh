#!/usr/bin/env bash
# Libera la cámara y /cmd_vel para lo del equipo 5. Corre en la Pi como pi (host, no en Docker):
#   bash /home/pi/yahboomcar_ws/eq05/liberar_eq05.sh          # detiene y revisa
#   bash /home/pi/yahboomcar_ws/eq05/liberar_eq05.sh --solo-ver   # solo revisa
#
# Por qué (memoria de Simón, 4 dic): al encender, capytown-stack.service (/home/pi/capytown_stack.sh)
# lanza en ros2_dev cuatro nodos de /root/capytown_nuestro que chocan con nuestro paquete:
#   camara_node.py   toma /dev/video0           -> vision_tag no puede abrir la cámara
#   tag_dock_node.py detección duplicada del tag
#   tablero_node.py  publica /cmd_vel           -> nuestro vigilante debe ser el ÚNICO
#   pit_real_node.py publica /cmd_vel
# Solo detiene esos cuatro. NO toca el bringup, micro-ROS, YB_Car_Node, el reset del ESP32 ni el
# servicio: tras un reinicio de la Pi vuelven, y hay que correr esto de nuevo.
# Hacerlo con las ruedas levantadas: matar un nodo que mandaba velocidad puede dejar la última orden.
set -uo pipefail
C=ros2_dev
NODOS='(camara_node|tag_dock_node|tablero_node|pit_real_node)\.py'   # sin ruta: el servicio los lanza con ruta relativa
ROS='source /opt/ros/humble/setup.bash; export ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-20};'

en_docker() { docker exec "$C" bash -c "$1"; }

echo "== procesos del stack viejo (en $C)"
en_docker "pgrep -af '$NODOS'" | sed 's/^/  /' || echo "  ninguno"

if [ "${1:-}" != "--solo-ver" ]; then
  if en_docker "pgrep -f '$NODOS'" >/dev/null; then
    echo "== deteniendo (SIGINT, luego SIGTERM, luego SIGKILL)"
    for sig in INT TERM KILL; do
      en_docker "pkill -$sig -f '$NODOS'" || true
      sleep 3
      en_docker "pgrep -f '$NODOS'" >/dev/null || break
      echo "  siguen vivos tras SIG$sig"
    done
  fi
  # el host ve también los procesos de los contenedores: si alguno sigue, está dentro o fuera de Docker
  if pgrep -af "$NODOS" >/dev/null; then
    echo "  FALLA: quedan procesos (probar: sudo pkill -KILL -f '$NODOS'):"
    pgrep -af "$NODOS" | sed 's/^/    /'
  else
    echo "  OK: detenidos"
  fi
fi

echo "== /cmd_vel (antes de lanzar lo nuestro: 0 publicadores; luego: solo vigilante)"
en_docker "$ROS ros2 topic info /cmd_vel -v 2>/dev/null | grep -E 'Publisher count|Node name' | sed 's/^/  /'"

echo "== cámara /dev/video0"
USA=$(en_docker 'for p in /proc/[0-9]*; do ls -l $p/fd 2>/dev/null | grep -q /dev/video0 && echo "$(basename $p) $(tr "\0" " " < $p/cmdline)"; done')
[ -z "$USA" ] && echo "  OK: libre" || { echo "  OCUPADA por:"; echo "$USA" | sed 's/^/    /'; }

echo "== bringup: ¿ya hay /odom? (si tiene 1 publicador, NO lanzar otro bringup)"
en_docker "$ROS ros2 topic info /odom 2>/dev/null | grep -i 'publisher count' | sed 's/^/  /'" || echo "  /odom no existe: lanzar el bringup"
en_docker "$ROS ros2 node list 2>/dev/null | sed 's/^/  nodo: /'"

echo "== hora de la Pi (UTC): compararla con la laptop; si difiere, sincronizar (ver docs/viernes_carrito.md)"
date -u '+  %Y-%m-%d %H:%M:%S UTC'
