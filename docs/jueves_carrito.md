# Jueves 3: el carrito real, paso a paso

El viernes es el último día con el carrito, así que hoy va primero lo físico. Tiempos aproximados.

**Llevar:** carrito con batería cargada, laptop, cinta métrica, cinta de pintor, plumón. Patrón A4 si Ernesto lo imprimió.

## 1. Instalar (10 min)

En la laptop, el paquete ya está armado en `Descargas\eq05_carrito.tar.gz`. Para rearmarlo después de cambiar código: `py carrito/scripts/armar_paquete.py`, desde la carpeta del repo.

Conectar la laptop al wifi del carrito. Luego, en PowerShell (cada comando pide la contraseña):

```powershell
scp $HOME\Downloads\eq05_carrito.tar.gz pi@10.42.0.1:/home/pi/
```

```powershell
ssh pi@10.42.0.1 'tar xzf eq05_carrito.tar.gz && bash eq05_carrito/instalar_eq05.sh'
```

El script hace todo esto:
- instala `paho-mqtt` en `ros2_dev` si falta (la rueda va incluida, porque el carrito puede no tener internet);
- ordena `/home/pi/yahboomcar_ws/eq05/`;
- reemplaza el paquete viejo;
- compila;
- corre las pruebas.

**Debe terminar con `108 passed`** (desde el 4 dic; antes eran 87). Si pytest no existe en el contenedor, lo dice y sigue.

## 2. Bringup y revisión (5 min)

```bash
ssh pi@10.42.0.1
docker exec -it ros2_dev bash
export ROS_DOMAIN_ID=20
source /root/yahboomcar_ws/eq05/entorno.sh
ros2 launch capytown_esan bringup.launch.py wheel_params:=/root/yahboomcar_ws/src/capytown_esan/config/wheel_params.yaml
```

En otra terminal del contenedor (los mismos `export` y `source`):

```bash
bash /root/yahboomcar_ws/eq05/verificar_eq05.sh
```

Anotar tres cosas:
- **el tópico de la IMU y a cuántos Hz publica**;
- si `/dev/video0` está libre;
- si hay otros nodos publicando en `/cmd_vel`.

Si la IMU **no** se llama `/imu`, cambiar `topico_imu` en `$EQ05/ws/src/capytown_carrito/config/carrito.yaml` y recompilar (`cd $EQ05/ws && colcon build`).

## 3. Medir el carrito: IMU, deriva y escalas (20 min)

En el piso del circuito, con 2,5 m libres adelante. Marcar con cinta de pintor el centro del eje delantero en el punto de partida.

`prueba_tramo` publica **directo** en `/cmd_vel`, así que no puede correr junto con el piloto ni con el vigilante. Alguien tiene que estar listo para levantar el carrito; Ctrl+C lo detiene.

```bash
ros2 run capytown_carrito prueba_tramo --ros-args -p modo:=giro -p angulo:=90.0
```

- **Si la IMU da el signo contrario al de la odometría, está invertida.** En ese caso, `k_rumbo: 0.0` y avisarme.
- `ca` = giro IMU / 90. Repetir con `-p angulo:=-90.0`.

```bash
ros2 run capytown_carrito prueba_tramo --ros-args -p modo:=recta -p k_rumbo:=0.0
ros2 run capytown_carrito prueba_tramo --ros-args -p modo:=recta -p k_rumbo:=2.0
```

Hacer **dos rectas de cada una**. En cada una, medir con la cinta el **avance real** y el **desvío lateral** contra una línea recta del punto de partida.

| Prueba | Odometría avance / lateral | IMU rumbo | Cinta avance | Cinta lateral |
|---|---|---|---|---|
| giro +90 | — | | — | — |
| giro −90 | — | | — | — |
| recta k=0 (1) | | | | |
| recta k=0 (2) | | | | |
| recta k=2 (1) | | | | |
| recta k=2 (2) | | | | |

- `cd` = avance de la cinta / 2,000.
- Poner `cd` y `ca` como `cd_inicial` y `ca_inicial` en `carrito.yaml`.
- **La diferencia de desvío lateral entre k=0 y k=2 va al informe**: es la justificación del cambio a lazo cerrado.

## 4. Visión (45 min)

Seguir [fase1_vision.md](fase1_vision.md) desde el paso 3 (el 2 ya lo hizo el instalador).

- **Sin el patrón A4,** saltar los intrínsecos y hacer la calibración conjunta en la cruz (`cabeceo` y `tag`), que absorbe la mayor parte del error.
- **Medir en el circuito,** en al menos un dock, a qué distancia de la cruz y a qué altura está el tag. Nuestra plantilla supone 38 cm y 10 cm.

Al final, `vision.yaml` tiene que quedar en `$EQ05/config/vision.yaml`.

## 5. Vigilante con las ruedas en el aire (10 min)

Esta prueba es solo del vigilante, sin piloto: una orden fija simula al piloto y `banco` simula el enlace del broker. Que el piloto se pausa con el vigilante ya está probado sin el carrito (`test_vigilancia.py`).

Carrito **levantado**, con las ruedas libres y el bringup corriendo. Abrir tres terminales del contenedor:

```bash
ros2 run capytown_carrito vigilante                    # T1
ros2 run capytown_carrito banco                        # T2 (publica /granprix/enlace)
ros2 topic pub -r 10 /cmd_vel_auto geometry_msgs/Twist "{linear: {x: 0.05}}"   # T3: las ruedas giran
```

1. En una cuarta terminal: `ros2 topic pub --once /granprix/orden std_msgs/String "{data: estop}"` → las ruedas paran. Matar y relanzar `banco` (el broker "vuelve"): **siguen paradas**.
2. `... "{data: reanudar}"` → vuelven a girar.
3. Ctrl+C en T2 (se cae el enlace) → **en ≤1,5 s** paran, por `sin_broker`. Al relanzar `banco`, vuelven.
4. Ctrl+C en T3 (el piloto se cuelga) → paran en 0,3 s, por `sin_orden`.
5. Probar una orden excesiva, `{linear: {x: 0.5}, angular: {z: 2.0}}`: `ros2 topic echo /cmd_vel` debe mostrar 0,2 y 0,8.

Anotar el tiempo del punto 3 (con `ros2 topic echo /vigilante/estado` en otra terminal se ve el cambio).

## 6. Primer tramo real E1 → E2 (20 min)

Carrito en el piso, en la cruz de E1:

```bash
ros2 launch capytown_carrito banco.launch.py calibracion:=/root/yahboomcar_ws/eq05/config/vision.yaml
ros2 topic pub --once /granprix/orden std_msgs/String "{data: iniciar}"
```

Mirar en el log de `piloto` y de `banco`:
- llegada a E2: error antes y después del acople;
- reintentos;
- tiempo del pit;
- `cd` y `ca`.

`/carrito/pit` trae la fila completa. Si sale bien, dejarlo seguir la vuelta entera.

Para grabar todo en un bag (se analiza el fin de semana sin el carrito):

```bash
cd $EQ05/logs && ros2 bag record -o jueves_vuelta1 /odom /imu /cmd_vel /cmd_vel_auto /tag/pose /pit/medicion /pit/calibracion /carrito/estado /carrito/pit /vigilante/estado /estacion/solicitud /estacion/resultado
```

## 7. Antes de irse

Traer los logs a la laptop (`$EQ05/logs`, y `$EQ05/fotos` si hubo calibración):

```powershell
scp -r pi@10.42.0.1:/home/pi/yahboomcar_ws/eq05/logs $HOME\Downloads\eq05_logs
```

Las fotos pueden tener personas: no se suben a ningún lado. Con la tabla del paso 3 y los bags, el viernes se ajusta y se corren las 4 vueltas.
