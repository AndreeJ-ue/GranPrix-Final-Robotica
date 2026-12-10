#!/usr/bin/env bash
# Instala o actualiza lo del equipo 5 en el carrito. Corre en la Pi como pi, desde /home/pi,
# después de descomprimir eq05_carrito.tar.gz (lo arma scripts/armar_paquete.py en la laptop):
#   tar xzf eq05_carrito.tar.gz && bash eq05_carrito/instalar_eq05.sh
# 1) paho-mqtt en ros2_dev si falta (rueda incluida: el carrito puede no tener internet)
# 2) ordenar_eq05.sh: eq05/ ordenado, paquete al día, compilado y probado
set -euo pipefail
C=ros2_dev
D=/home/pi/eq05_carrito
cd /home/pi

echo "== paho-mqtt en $C"
if docker exec "$C" python3 -c 'import paho.mqtt' 2>/dev/null; then
  docker exec "$C" python3 -c 'import paho.mqtt as m; print("  ya estaba:", m.__version__)'
else
  docker exec "$C" rm -rf /tmp/eq05_ruedas
  docker cp "$D/ruedas" "$C":/tmp/eq05_ruedas
  # con pip si existe; si no, una rueda pura de Python se instala descomprimiéndola
  docker exec "$C" bash -c 'cd /tmp/eq05_ruedas && for w in *.whl; do python3 -m pip install --no-deps --no-index $w >/dev/null 2>&1 || python3 -m zipfile -e $w /usr/local/lib/python3.10/dist-packages/; done; rm -rf /tmp/eq05_ruedas'
  docker exec "$C" python3 -c 'import paho.mqtt as m; print("  instalado:", m.__version__)'
fi

echo "== paquete"
rm -rf /home/pi/eq05_paquete
cp -r "$D/capytown_carrito" /home/pi/eq05_paquete
bash "$D/ordenar_eq05.sh"

docker cp "$D/verificar_eq05.sh" "$C":/root/yahboomcar_ws/eq05/verificar_eq05.sh
cp "$D/diag_vision.py" /home/pi/yahboomcar_ws/eq05/diag_vision.py 2>/dev/null || docker cp "$D/diag_vision.py" "$C":/root/yahboomcar_ws/eq05/diag_vision.py
# liberar_eq05.sh corre en el host (usa docker exec): va a la carpeta montada eq05/
cp "$D/liberar_eq05.sh" /home/pi/yahboomcar_ws/eq05/liberar_eq05.sh 2>/dev/null   || docker cp "$D/liberar_eq05.sh" "$C":/root/yahboomcar_ws/eq05/liberar_eq05.sh
rm -rf "$D" /home/pi/eq05_carrito.tar.gz
echo "== instalado. Siguiente, en el host (libera cámara y /cmd_vel del stack viejo):"
echo "   bash /home/pi/yahboomcar_ws/eq05/liberar_eq05.sh"
echo "   y luego, en el contenedor: bash /root/yahboomcar_ws/eq05/verificar_eq05.sh"
