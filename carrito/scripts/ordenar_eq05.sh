#!/usr/bin/env bash
# Ordena todo lo del equipo 5 en el carrito bajo /home/pi/yahboomcar_ws/eq05
# (= /root/yahboomcar_ws/eq05 en ros2_dev), con su propio workspace de colcon.
#
# Corre en la Pi como usuario pi. Antes, desde la laptop (en la carpeta del repo):
#   scp -r carrito/capytown_carrito pi@10.42.0.1:/home/pi/eq05_paquete
# (o, más simple: instalar_eq05.sh, que lo llama solo)
#
# Qué hace:
#   - crea eq05/{ws/src, config, fotos, logs} y eq05/entorno.sh
#   - mueve (no borra) nuestras fotos y vision.yaml del workspace compartido a eq05/
#   - pone el paquete al día en eq05/ws/src y lo compila ahí
#   - quita nuestras copias viejas: /home/pi/capytown_carrito, /home/pi/vision.py y
#     src|build|install/capytown_carrito del workspace compartido
# No toca nada de otros equipos ni del curso (capytown_esan, rc1/, etc.).
set -euo pipefail

C=ros2_dev
NUEVO=/home/pi/eq05_paquete
DUENO="$(id -u):$(id -g)"

if [ ! -f "$NUEVO/setup.py" ]; then
  echo "Falta $NUEVO/setup.py: primero el scp del paquete desde la laptop." >&2
  exit 1
fi

echo "== en el contenedor: carpetas, fotos y paquete viejo"
docker exec -i -e DUENO="$DUENO" "$C" bash -s <<'EOF'
set -euo pipefail
W=/root/yahboomcar_ws
E=$W/eq05
mkdir -p "$E/ws/src" "$E/config" "$E/fotos" "$E/logs"

# solo nuestras subcarpetas y archivos de fotos (por si otro equipo usa fotos/)
for f in primera segunda tablero poses_d1 cruz_d1 cruz_d2 cruz_d3 cruz_d4 prueba_d1 prueba_640.png prueba_1280.png; do
  if [ -e "$W/fotos/$f" ]; then
    if [ -e "$E/fotos/$f" ]; then echo "  ya existe eq05/fotos/$f: dejo fotos/$f donde está"
    else mv "$W/fotos/$f" "$E/fotos/" && echo "  fotos/$f -> eq05/fotos/"; fi
  fi
done
rmdir "$W/fotos" 2>/dev/null && echo "  fotos/ quedó vacía: borrada" || true

if [ -f "$W/vision.yaml" ] && [ ! -e "$E/config/vision.yaml" ]; then
  mv "$W/vision.yaml" "$E/config/vision.yaml" && echo "  vision.yaml -> eq05/config/"
fi

for d in src build install; do
  if [ -e "$W/$d/capytown_carrito" ]; then rm -rf "$W/$d/capytown_carrito" && echo "  borrado $d/capytown_carrito"; fi
done
rm -rf "$E/ws/src/capytown_carrito"

cat > "$E/LEEME.txt" <<'TXT'
Equipo 5 - GranPrix Delivery (Robotica ESAN 2026-II)
Todo lo nuestro esta en esta carpeta. Por favor no borrar ni mover.
  ws/      workspace de colcon propio (no se compila con el del carrito)
  config/  calibracion de la camara (vision.yaml)
  fotos/   capturas de calibracion
  logs/    bags y pits.csv
Uso:  source /root/yahboomcar_ws/eq05/entorno.sh
TXT

cat > "$E/entorno.sh" <<'TXT'
# source /root/yahboomcar_ws/eq05/entorno.sh
source /opt/ros/humble/setup.bash
source /root/yahboomcar_ws/install/setup.bash
[ -f /root/yahboomcar_ws/eq05/ws/install/setup.bash ] && source /root/yahboomcar_ws/eq05/ws/install/setup.bash
export EQ05=/root/yahboomcar_ws/eq05
TXT
EOF

echo "== paquete al día"
docker cp "$NUEVO" "$C:/root/yahboomcar_ws/eq05/ws/src/capytown_carrito"
rm -rf "$NUEVO"
for f in /home/pi/capytown_carrito /home/pi/vision.py; do
  if [ -e "$f" ]; then rm -rf "$f" && echo "  borrado $f"; fi
done

echo "== compilar en eq05/ws"
docker exec -i -e DUENO="$DUENO" "$C" bash -s <<'EOF'
set -e
source /opt/ros/humble/setup.bash
source /root/yahboomcar_ws/install/setup.bash
cd /root/yahboomcar_ws/eq05/ws
find src -name __pycache__ -prune -exec rm -rf {} +
colcon build 2>&1 | tail -3
source install/setup.bash
python3 -m pytest -q src/capytown_carrito/test 2>&1 | tail -3 || echo "  (pytest no disponible o fallaron pruebas)"
# que pi pueda hacer scp directo a eq05/ sin docker cp
chown -R "$DUENO" /root/yahboomcar_ws/eq05
EOF

echo "== listo"
cd /home/pi/yahboomcar_ws && du -sh eq05 eq05/* 2>/dev/null
ls eq05/fotos
