# Fase 1 · Visión del tag: guía de laboratorio

**Meta:** con el carrito quieto a ~28 cm del tag, 20 lecturas con dispersión < 0,5 cm y < 0,5°,
y la pose correcta cuando el carrito está corrido y girado.

Todo el cálculo pesado (calibrar, medir, revisar) corre en la laptop sobre fotos. En el carrito
solo se toman fotos y, al final, se lanza el nodo `vision_tag`.

En la laptop, los comandos `python -m capytown_carrito.calibrar_vision ...` se corren desde la
carpeta `carrito/capytown_carrito` (necesitan `opencv-python`, `numpy` y `pyyaml`).

## Lo que aprendimos antes de empezar (pruebas con imágenes sintéticas)

| | Error lateral medio (p95) | Error de giro medio (p95) |
|---|---|---|
| 640×480, solvePnP solo | 1,23 cm (2,96) | 1,83° (4,29) |
| 640×480, ajuste en el piso | 0,71 cm (1,71) | 1,04° (2,48) |
| **1280×720, ajuste en el piso** | **0,13 cm (0,35)** | **0,19° (0,49)** |

- Un tag de 6 cm a 28 cm da muy poca información sobre el **giro**. Además, el tag está a ~38 cm
  del centro del carrito, así que cada grado de giro mal medido se vuelve ~0,66 cm de error lateral.
- Usar que el carrito va por el piso (3 incógnitas en vez de 6) ayuda, y subir la resolución ayuda más.
  **Si la cámara da 1280×720, usarla en el pit.**
- El ajuste en el piso necesita bien calibrados el **cabeceo** de la cámara y la **altura** del tag.
  Si están mal, la lectura no calza y se descarta (no mide mal en silencio).
- Medir la pose del tag con regla no alcanza: se calibra con fotos con el carrito en la cruz.

## Materiales

- [ ] Carrito con batería, laptop en su hotspot (`ssh pi@10.42.0.1`, contenedor `ros2_dev`).
- [ ] Tags 36h11 **ID 1 a 4** de 6 cm exactos. Se imprimen con la herramienta del curso, al 100 %, y se
      mide el lado negro con regla:
      `python herramienta_apriltag.py crear --id 1 --tamano-mm 60` (en `GranPrix/estacion/herramientas`).
- [ ] Tablero de ajedrez impreso y pegado en algo rígido (9×6 esquinas interiores; medir el lado del cuadro).
- [ ] Cinta, regla, transportador. Una cruz en el piso y el tag de pie, de frente, a ~38 cm del centro del carrito.

## Lo que ya sabemos del carrito (revisado el 2026-12-01)

- Cámara en `/dev/video0`: MJPG 1280×720 a 59 fps y 640×480 a 99 fps. Detección del tag en el Pi5:
  33 ms a 1280×720 y 10 ms a 640×480. Lente gran angular con distorsión visible: **calibrar sí o sí**.
- No hay driver ROS de cámara corriendo (Yahboom abre la cámara con `cv2.VideoCapture(0)`).
  Nuestro `vision_tag` también la abre directo; `capturar` igual, así que **no pueden correr a la vez**.
- Contenedor `ros2_dev`: Python 3.10, OpenCV 4.8.1 con `ArucoDetector` y 36h11, PyYAML, paho-mqtt.
- `/servo_s1` y `/servo_s2` los usan programas de Yahboom: si mueven la cámara, dejarla fija antes de calibrar.
- **Detección con OpenCV 4.8.1 (la del carrito):** con los valores por defecto no ve tags que tengan
  un marco negro alrededor (los cubos del laboratorio): descarta el tag por estar anidado y se queda
  con el marco. `core/vision.py` hace una segunda pasada con `minMarkerDistanceRate = 0,01` solo si
  falta el tag. Verificado en el carrito: 4 de 4 tags en 10 de 10 fotos, con el mismo cuadrilátero
  que OpenCV 5.0 en la laptop (áreas a 1,5 %). Los tags de los cubos son 36h11, IDs 1 a 4, pegados
  girados 180°: también se maneja (el orden de esquinas sale de la imagen).
- El paso 1 de abajo ya está hecho; queda como referencia.

## 1. Revisar la cámara (en el contenedor)

```bash
ssh pi@10.42.0.1
docker exec -it ros2_dev bash
source /root/yahboomcar_ws/install/setup.bash
ros2 topic list | grep -i -E "image|camera"          # anotar el tópico de la imagen y de camera_info
ros2 topic hz /image_raw                              # (el tópico que salga)
ros2 topic echo /image_raw --once --field encoding    # y width / height
python3 -c "import cv2; print(cv2.__version__, hasattr(cv2,'aruco'))"
v4l2-ctl --list-formats-ext 2>/dev/null | head -40     # ¿soporta 1280x720?
```

Anotar: tópico, resolución, encoding, fps, versión de OpenCV. Si `cv2.aruco` no existe hay que
instalar `opencv-contrib-python` o usar `pupil_apriltags` (lo que usa la herramienta del curso).

## 2. Instalar el paquete en el carrito

El carrito lo comparten varios equipos: **todo lo nuestro va en `/home/pi/yahboomcar_ws/eq05`**
(= `/root/yahboomcar_ws/eq05` en el contenedor), con su propio workspace de colcon. Así un
`colcon build` de otro equipo no toca nuestro paquete, y el nuestro no toca los suyos.

```
eq05/
├── ws/src/capytown_carrito/   paquete (build/ e install/ propios en ws/)
├── config/vision.yaml         calibración
├── fotos/                     capturas (pueden salir personas: no subirlas a ningún lado)
├── logs/                      bags y pits.csv
├── entorno.sh                 source de ROS + carrito + nuestro ws
└── LEEME.txt
```

Se instala y actualiza con `eq05_carrito.tar.gz` + `instalar_eq05.sh` (ver [jueves_carrito.md](jueves_carrito.md), paso 1), que llama a `ordenar_eq05.sh` y además limpia las copias viejas.
Para actualizar el paquete después (la carpeta es de `pi`, el `scp` va directo, sin `docker cp`):

```bash
# laptop, en la carpeta del repo
ssh pi@10.42.0.1 'rm -rf /home/pi/yahboomcar_ws/eq05/ws/src/capytown_carrito'
scp -r carrito/capytown_carrito pi@10.42.0.1:/home/pi/yahboomcar_ws/eq05/ws/src/
# en el contenedor:
source /root/yahboomcar_ws/eq05/entorno.sh
cd $EQ05/ws && colcon build && source install/setup.bash
```

## 3. Calibrar la cámara (intrínsecos)

```bash
python3 -m capytown_carrito.capturar --carpeta /root/yahboomcar_ws/eq05/fotos/tablero --n 25 --cada 2 --prefijo tablero
```

Mover el tablero entre fotos: cerca y lejos, inclinado, en las esquinas de la imagen. Luego, en la laptop:

```
scp -r pi@10.42.0.1:/home/pi/yahboomcar_ws/eq05/fotos .
python -m capytown_carrito.calibrar_vision camara fotos/tablero --tablero 9x6 --cuadro 0.025 -c vision.yaml
```

Error RMS bueno: < 0,5 px. Anotar en `vision.yaml` la altura `z` y el avance `x` de la cámara medidos con regla.

## 4. Cabeceo y tag del dock 1

Carrito en la cruz del dock 1 y en 3 o más poses medidas con regla y transportador. Una carpeta por
pose; el prefijo lleva la pose real (metros, metros, grados):

```bash
for P in "dx+0.000_dy+0.000_th+0.0" "dx+0.000_dy+0.030_th+5.0" "dx+0.000_dy-0.030_th-5.0" "dx+0.020_dy+0.000_th+6.0"; do
  read -p "Pon el carrito en $P y pulsa Enter"
  python3 -m capytown_carrito.capturar --carpeta /root/yahboomcar_ws/eq05/fotos/poses_d1 --n 5 --prefijo dock1_$P
done
```

En la laptop: `python -m capytown_carrito.calibrar_vision cabeceo fotos/poses_d1 --dock 1 -c vision.yaml`

## 5. Tag de los docks 2, 3 y 4

Solo la cruz, 5 fotos por dock (`--prefijo dock2` etc.), y:
`python -m capytown_carrito.calibrar_vision tag fotos/cruz_d2 --dock 2 -c vision.yaml`

## 6. Prueba de la fase 1

20 fotos con el carrito quieto en una pose medida, por ejemplo `dock1_dx+0.015_dy-0.020_th+3.0`:

```
python -m capytown_carrito.calibrar_vision medir fotos/prueba_d1 --dock 1 -c vision.yaml --csv fase1_d1.csv
```

Dice `FASE 1: CUMPLE` o `NO CUMPLE`, y el sesgo contra la pose medida con regla.

## 7. En vivo

Subir `vision.yaml` desde la laptop y lanzar:

```
scp vision.yaml pi@10.42.0.1:/home/pi/yahboomcar_ws/eq05/config/
```

```bash
source /root/yahboomcar_ws/eq05/entorno.sh
ros2 launch capytown_carrito vision.launch.py calibracion:=/root/yahboomcar_ws/eq05/config/vision.yaml
ros2 topic echo /tag/estado      # dx, dy, dth, err_px, ms por cuadro y fps de la cámara
```

## Qué llevar de vuelta

`vision.yaml`, los CSV de `medir`, los ms por cuadro y las respuestas del paso 1.
