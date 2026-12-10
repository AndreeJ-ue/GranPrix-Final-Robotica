# Simón · Nuestro paquete en el simulador ROS (WSL), antes del lab

**Objetivo:** correr el **mismo paquete que va al carrito** (`capytown_carrito`, commit de hoy) en el
simulador Yahboom con RViz: 1 vuelta, luego 4, y provocar las fallas que vimos el 7 dic para comprobar
que el piloto reacciona bien. WSL es **solo simulación**: mañana el carrito y los brazos se prueban
en el lab.

**Listo cuando:** P1 a P7 de la sección 4 dan lo esperado. Mandar a Andreé el log de la terminal T3 y
una captura del tablero (`http://localhost:8080`) por cada prueba.

## 1. Qué reproduce el simulador y qué no

| Del carrito real | En el simulador | Consecuencia |
|---|---|---|
| Odometría propia en `/odom_eq05` | Sí: `relevo_odom` pasa el `/odom` del simulador a `/odom_eq05` | El piloto lee el mismo tópico que en el carrito |
| Saltos, cortes y congelamientos de la odometría | Sí, a pedido (`ros2 param set /relevo_odom modo ...`) | P3–P5 |
| Tag que no se ve | Sí, a pedido (`ros2 param set /adaptador_sim ocultar N`) | P6 |
| Bandera roja, E-STOP | Sí (`banco` y el tablero) | P7–P8 |
| Giro, acople suave, rumbo de la odometría, 4 vueltas, estaciones con `banco` | Sí, es el mismo código | P1–P2 |
| Cámara real (tag de 6 cm, lectura "de frente", focal) | **No**: los tags son virtuales y salen bien | Que la visión ande aquí no prueba la cámara real |
| El carrito gira 0,82 de lo pedido, zona muerta, retardo de los motores, batería | **No**: el robot simulado obedece casi perfecto (y es mecanum) | El giro y el acople reales se ven solo en el lab |
| Reinicio de la Pi (EKF en `/odom`, servicio viejo, hora) | No aplica | Lo cubre la guía del lab |

## 2. Instalar (una vez)

Si ya tienes ROS 2 Humble y el simulador de V2.5 compilado (tu guía `v25/guias_v25/02`), salta al
paso 2.3.

### 2.1 Repo y simulador

```bash
cd ~ && git clone --recurse-submodules https://github.com/AndreeJ-ue/GranPrix-Final-Robotica.git   # o: cd ~/GranPrix-Final-Robotica && git pull
cd ~/GranPrix-Final-Robotica/simulador/yahboomcar_ws
source /opt/ros/humble/setup.bash
colcon build --symlink-install
```

### 2.2 Tags virtuales (V2.5)

```bash
cd ~/GranPrix-Final-Robotica/v25
/usr/bin/python3 -m venv --system-site-packages .venv
source .venv/bin/activate
python -m pip install 'opencv-contrib-python==4.10.0.84' 'numpy==1.21.5'
deactivate
```

### 2.3 Nuestro paquete

```bash
sudo apt install -y python3-yaml
python3 -m pip install --user 'paho-mqtt==2.1.0' 'opencv-contrib-python==4.10.0.84' 'numpy==1.21.5'
mkdir -p ~/eq05_ws/src && ln -sfn ~/GranPrix-Final-Robotica/carrito/capytown_carrito ~/eq05_ws/src/capytown_carrito
cd ~/eq05_ws && source /opt/ros/humble/setup.bash && colcon build --symlink-install
source install/setup.bash
python3 -m pytest -q src/capytown_carrito/test        # 135 passed
```

Si `colcon build` se queja de `cv_bridge`: `sudo apt install -y ros-humble-cv-bridge`.

## 3. Lanzar (4 terminales)

En **cada** terminal, primero:

```bash
export ROS_DOMAIN_ID=20 ROS_LOCALHOST_ONLY=1
source /opt/ros/humble/setup.bash
source ~/GranPrix-Final-Robotica/simulador/yahboomcar_ws/install/setup.bash
source ~/eq05_ws/install/setup.bash
```

| Terminal | Comando |
|---|---|
| T1 · simulador | `ros2 launch yahboomcar_sim sim.launch.py world:=arena_rc1 noise:=medium autopilot:=false start:=1.0,1.0,-1.570796` |
| T2 · tags virtuales | `cd ~/GranPrix-Final-Robotica/v25 && source .venv/bin/activate && python3 -m carrito.tags_virtuales --simulacion` |
| T3 · nuestro paquete | `ros2 launch capytown_carrito simulador.launch.py vueltas:=1` |
| T4 · órdenes | `ros2 topic pub --once /granprix/orden std_msgs/String "{data: iniciar}"` |

- `start:=1.0,1.0,-1.570796` deja al carrito **en la cruz de E1 mirando a su tag**. Es obligatorio:
  el piloto toma esa posición como referencia de rumbo (igual que en el carrito real).
- **No** correr `tanda_vision` de V2.5: publica en `/cmd_vel` y pelea con nuestro vigilante.
- Tablero: `http://localhost:8080` (botón **Iniciar** = el comando de T4).
- Para repetir: Ctrl+C en T3 y T1, y volver a lanzarlos (el carrito vuelve a E1).

Comprobación antes de iniciar (T4):

```bash
ros2 topic hz /odom_eq05          # ~ la frecuencia del simulador
ros2 topic echo /tag/pose --once  # frame_id: dock1
```

## 4. Pruebas

En T3 se ven los estados del piloto (`ACOPLANDO`, `ESPERANDO`, `INTERCAMBIO`, `NAVEGANDO`...) y lo que
dice `banco` (`E1: cambiando`, `vuelta 1: ... -> VÁLIDA`).

| # | Qué hacer | Lo esperado | Anotar |
|---|---|---|---|
| P1 | 1 vuelta (`vueltas:=1`), iniciar | `banco`: `vuelta 1: ... pits [1, 2, 3, 4] -> VÁLIDA`; piloto termina en `FIN` | Tiempo de la vuelta; errores antes→después de cada pit (tablero) |
| P2 | Relanzar con `vueltas:=4` | 4 vueltas `VÁLIDA`, `FIN` | Tiempo total, reintentos |
| P3 | Odometría congelada: en el **giro** al salir de E1, en T4 `ros2 param set /relevo_odom modo congelar` | En ~1,5 s el piloto va a `FALLA` con `giro sin respuesta de /odom (¿se cortó el ESP32?)` y el carrito **se detiene** (no da vueltas) | Cuánto giró antes de parar |
| P4 | Odometría cortada: relanzar; en plena **recta** `modo cortar`, esperar 4 s, `modo normal` | El carrito se queda quieto mientras no hay odometría (`cortes_odom` sube en `ros2 topic echo /carrito/estado`) y sigue solo al volver; la vuelta sigue siendo válida | ¿Siguió solo? |
| P5 | Salto de odometría: en plena recta `modo saltar` y enseguida `modo normal` | `saltos_odom` sube a 1; el carrito sigue derecho; vuelta válida | ¿Se desvió? |
| P6 | Tag que no se ve: antes de llegar a E2, `ros2 param set /adaptador_sim ocultar 2` | Llega, no ve el tag: `sin tag en la entrada`, reintentos, y al final `FALLA ... (no se ve el tag)`. Repetir poniendo `ocultar 0` durante los reintentos: debe recuperarse y seguir | En qué estado quedó, cuántos reintentos |
| P7 | Bandera roja: en plena recta `ros2 param set /banco bandera roja`; 5 s después `bandera verde` | Se detiene enseguida (`/vigilante/estado`: `bandera_roja`) y **sigue solo** con la verde; sin intervención | ¿Siguió solo? |
| P8 | E-STOP: botón del tablero, luego **Reanudar** | Se detiene; queda detenido aunque pase el tiempo; sigue al reanudar | — |

Valores para volver a normal: `ros2 param set /relevo_odom modo normal`,
`ros2 param set /adaptador_sim ocultar 0`, `ros2 param set /banco bandera verde`.

## 5. Opcional: la misma vuelta con MQTT y Race Control (todo en WSL)

Para ensayar el lado del lab sin hardware. Terminales extra:

```bash
sudo apt install -y mosquitto mosquitto-clients && mosquitto -v                  # broker
cd ~/GranPrix-Final-Robotica/vendor/granprix/pc-race && python3.12 -m venv .venv && source .venv/bin/activate && pip install . && GRANPRIX_CONSOLA=0 GRANPRIX_API_PORT=8099 pc-race   # Race Control: tablero en :8099 (el 8080 es del carrito)
cd ~/GranPrix-Final-Robotica/estacion/brazo_mqtt && python3 estaciones_simuladas.py --broker localhost --t-cambio 6
```

Y en T3: `ros2 launch capytown_carrito simulador.launch.py mqtt:=true broker:=127.0.0.1 vueltas:=1`.
Crear la tanda en `http://localhost:8099` (equipo 5 → carrera). Lo esperado: el ranking de Race
Control cuenta 1 vuelta válida. (Hoy, 9 dic, esta cadena ya dio 1 vuelta válida en Race Control con el
carrito simulado sin ROS; falta con ROS.)

## 6. Si algo falla

| Síntoma | Qué hacer |
|---|---|
| `Package 'capytown_carrito' not found` | `source ~/eq05_ws/install/setup.bash` en esa terminal |
| El piloto no hace nada tras iniciar | `ros2 topic hz /odom_eq05` (¿corre `relevo_odom`?) y `ros2 topic echo /granprix/turno` (¿corre `banco`?) |
| `FALLA ... no se ve el tag` en E1 al iniciar | ¿Corre T2? ¿El carrito arrancó en `1.0,1.0,-1.570796`? `ros2 topic echo /granprix/sim/tag_pose/e1` |
| El carrito no se mueve aunque el piloto manda | `ros2 topic echo /vigilante/estado`: dice por qué frena |
| `ModuleNotFoundError: cv2` o `paho`, o fallan las pruebas de visión | Paso 2.3 (fuera del venv de V2.5). No instalar `python3-opencv` de apt: es 4.5 y le falta `ArucoDetector` |
| Dos nodos en `/cmd_vel` | Cerrar `tanda_vision` o el piloto automático (`autopilot:=false`) |
