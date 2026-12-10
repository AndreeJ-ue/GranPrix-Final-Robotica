# Plan del 10 de diciembre · Carrera integrada carrito + brazos (último intento)

## La meta

**Race Control cuenta vueltas válidas del equipo 5 con los 4 brazos reales haciendo los cambios.**
Una vuelta es válida si hay pits `ok` en E1, E2, E3 y E4, en ese orden, dentro de la ventana de la
vuelta. Lo que vimos del mejor grupo es exactamente eso: el carrito llega, se acopla con el tag, el
brazo cambia el cubo y el carrito sigue.

Se sube por escalones. **No se pasa al siguiente sin cumplir el anterior**, y lo que se logra queda
grabado (bag + video) aunque después algo falle.

| Nivel | Qué | Prueba que pasó |
|---|---|---|
| 1 | Carrito real, estaciones simuladas dentro del carrito (`banco`) | `banco` dice `VÁLIDA` en 1 vuelta |
| 2 | Carrito real + MQTT + Race Control + 4 estaciones simuladas en la laptop | Race Control cuenta 1 vuelta válida |
| 3 | Igual, con **E1 real** (brazo) y E2–E4 simuladas | Race Control cuenta 1 vuelta válida, el cubo A queda en la cuna |
| 4 | **Los 4 brazos reales** | Race Control cuenta 1 vuelta válida |
| 5 | 4 brazos, **4 vueltas** (16 cambios) | Race Control cuenta 4 vueltas válidas |

Si el día se acaba en el nivel 4 con 1 o 2 vueltas válidas, eso ya es la carrera integrada; el nivel 5
depende sobre todo del tiempo de cada cambio del brazo (ver "Presupuesto de tiempo").

## Hoy en la noche (antes de ir)

| Quién | Qué | Guía |
|---|---|---|
| Simón | Race Control + broker en WSL, 1 vuelta válida con carrito y estaciones simuladas | `docs/wsl/simon_race_control.md` |
| Diego | Pruebas y ensayo de las 4 estaciones por MQTT; inventario de cubos | `docs/wsl/diego_estaciones.md` |
| Sergio | Leer `docs/lab/sergio_brazos.md` y `estacion/brazo_mqtt/cambio_sergio.py`: ¿falta algo de su código? | — |
| Ernesto | Imprimir la hoja de medidas | `docs/lab/ernesto_medidas.md` |
| Andreé | Cargar las baterías del carrito. Llevar en la laptop `Descargas\eq05_carrito.tar.gz` (paquete del 9 dic, 131 pruebas) | — |

**Llevar:** batería cargada (y la de repuesto si hay), cable Ethernet (Pi ↔ switch del lab) y, si la
laptop no tiene puerto, un adaptador USB-Ethernet; cinta métrica, cinta de pintor, transportador,
los cubos A/B/C con su tag.

## Al llegar: 5 minutos con el profe

1. ¿Están el broker (`192.168.50.10`) y Race Control del curso? ¿Usuario y clave para `carrito05`?
2. ¿El carrito puede conectarse a la red del lab (cable a un switch o Wi-Fi del lab)?
3. ¿Podemos correr nuestro código en los 4 brazos durante la prueba?
4. ¿Cuánto dura la tanda? (La simulación supone 12 min.) ¿Se puede reponer el almacén a mano?
5. IDs de los tags de las estaciones (¿1–4?).

Anotar las respuestas aquí:

| Pregunta | Respuesta |
|---|---|
| Broker / Race Control del curso | |
| Carrito en la red del lab | |
| Nuestro código en los brazos | |
| Duración de la tanda / reponer almacén | |
| IDs de los tags | |

## Tres frentes en paralelo

| Frente | Personas | Bloques |
|---|---|---|
| **Carrito** | Andreé (+ Simón al inicio) | C0 → C5 |
| **Brazos** | Sergio + Diego | B0 → B3 |
| **Red, Race Control y evidencia** | Simón + Ernesto | R0 → R2, medidas, video |

Luego todos juntos en la integración (I1 → I4).

---

## Frente carrito

Cada prueba tiene su criterio. Si no se cumple, ir a "Si algo falla" antes de repetir.

### C0 · Arranque (15 min, cada vez que la Pi se reinicia)

```powershell
ssh -t pi@10.42.0.1 "sudo date -u -s @$([DateTimeOffset]::UtcNow.ToUnixTimeSeconds())"
```

```powershell
scp $HOME\Downloads\eq05_carrito.tar.gz pi@10.42.0.1:/home/pi/
```

```powershell
ssh pi@10.42.0.1 'tar xzf eq05_carrito.tar.gz && bash eq05_carrito/instalar_eq05.sh'
```

```powershell
ssh pi@10.42.0.1 'bash /home/pi/yahboomcar_ws/eq05/liberar_eq05.sh'
```

Criterio: `131 passed`, `/cmd_vel` con 0 publicadores, cámara libre, hora correcta. En **cada**
terminal del contenedor: `export ROS_DOMAIN_ID=20` y `source /root/yahboomcar_ws/eq05/entorno.sh`.

### C1 · Odometría propia (10 min)

El `/odom` del bringup es un EKF que no ve los giros (IMU en 0). El paquete usa `odom_corrector` en
`/odom_eq05`. Para probar sin el launch:

```bash
ros2 run capytown_esan odom_corrector --ros-args --params-file /root/yahboomcar_ws/src/capytown_esan/config/wheel_params.yaml -p output_topic:=/odom_eq05 -p publish_tf:=false
```

```bash
ros2 topic hz /odom_eq05
ros2 run capytown_carrito prueba_tramo --ros-args -p modo:=giro -p angulo:=90.0 -p cerrado:=true -p topico_odom:=/odom_eq05
ros2 run capytown_carrito prueba_tramo --ros-args -p modo:=recta -p cerrado:=true -p k_rumbo:=2.0 -p topico_odom:=/odom_eq05
```

Criterio: ~11 Hz estables; el giro real (contra cinta en el piso) entre 85° y 95°; la recta real
1,9–2,1 m con desvío lateral < 5 cm. Anotar el avance real: `cd_inicial` = avance / 2,00.
**Parar este `odom_corrector` (Ctrl+C) antes de lanzar `banco` o `carrera`**: ellos lanzan el suyo.

### C2 · Visión en las 4 cruces (20 min, con Ernesto)

Carrito centrado en cada cruz, mirando a su tag, sin `banco` corriendo:

```bash
python3 /root/yahboomcar_ws/eq05/diag_vision.py --n 3 --resumen --config /root/yahboomcar_ws/eq05/ws/install/capytown_carrito/share/capytown_carrito/config/vision.yaml | grep -E "tag|RESUMEN"
```

(El instalador deja `diag_vision.py` en `/root/yahboomcar_ws/eq05/`.)

Criterio por cruz: ve el ID correcto y `pnp: dx` y `dy` entre −3 y +3 cm. El `dth` de la cámara **no se
usa** (no es confiable con este tag); el rumbo sale de la odometría.

### C3 · Una vuelta con `banco` (nivel 1, 15 min)

Carrito **centrado y derecho** en la cruz de E1, mirando a su tag: esa es su referencia de rumbo.

```bash
ros2 launch capytown_carrito banco.launch.py vueltas:=1 t_cambio:=5.0
```

Tablero `http://10.42.0.1:8080` → **Iniciar**. Grabar (otra terminal):

```bash
cd $EQ05/logs && ros2 bag record -o banco_$(date +%H%M) /odom_eq05 /odom_raw /cmd_vel /cmd_vel_auto /tag/pose /tag/estado /carrito/estado /carrito/pit /vigilante/estado /estacion/solicitud /estacion/resultado
```

Criterio: el log de `banco` dice `vuelta 1: ... -> VÁLIDA`. Mirar en el tablero el error antes/después
de cada pit.

### C4 · `banco` con el tiempo del brazo (10 min)

Cuando Sergio tenga el tiempo de un cambio real (B2), repetir C3 con `t_cambio:=` ese tiempo. Criterio:
sin `tiempo agotado en INTERCAMBIO` (el límite ahora es 120 s, `t_intercambio` en `carrito.yaml`).

### C5 · Cuatro vueltas con `banco` (opcional, si los brazos van atrasados)

`vueltas:=4`. Sirve como evidencia de respaldo del carrito.

---

## Frente brazos (Sergio + Diego)

Detalle en `docs/lab/sergio_brazos.md` y `estacion/brazo_mqtt/README.md`.

| Bloque | Qué | Criterio |
|---|---|---|
| B0 | En cada brazo: JupyterLab abre, celdas de Sergio sin `main`, `mc` y `cap` existen; subir `estacion_brazo.py`, `cambio_sergio.py` y el `.whl` de paho | `import paho.mqtt` funciona |
| B1 | `T_BASE_CAM` de cada brazo (`calibrar_T_base_cam`, 8 puntos) | Error medio < 10 mm |
| B2 | Con el carrito en la cruz (apagado o quieto): `POSE_MONITOREO` ve la cuna, `registrar_cuna`, y `cambio(...)` en seco con la pieza de esa estación | Secuencia completa sin chocar. **Tiempo** de cada cambio anotado |
| B3 | `Estacion(n=N, broker=IP, simular=8.0).iniciar()` y luego con `cambio=crear_cambio(globals(), n=N)` | En `mosquitto_sub` aparece `granprix/estacion/N/estado` cada 1 s |

El brazo de E1 primero: es el del nivel 3.

---

## Frente red y Race Control (Simón + Ernesto)

### R0 · Decidir la red (primeros 30 min)

El carrito es un punto de acceso Wi-Fi (`10.42.0.1`); los brazos están en la red del lab. El broker tiene
que ser alcanzable por **los dos**. Probar en este orden y quedarse con la primera que funcione:

| Opción | Cómo | Prueba |
|---|---|---|
| **A** · Broker y Race Control del curso | La Pi entra a la red del lab con un cable Ethernet al switch (su Wi-Fi sigue siendo el punto de acceso para la laptop) | En la Pi: `ping -c 3 192.168.50.10`; en un Jetson (celda): `import socket; socket.create_connection(("192.168.50.10", 1883), 2)` |
| **B** · Broker y Race Control nuestros, en una laptop con dos redes | Laptop: Wi-Fi al carrito + cable (o 2.º adaptador) a la red del lab. `amqtt -c herramientas\broker_lan.yaml` y Race Control en **Windows** (no en WSL: el NAT no deja entrar). Abrir el puerto 1883 en el firewall | La Pi llega a la IP de la laptop en `10.42.0.x`; los Jetson a la IP de la laptop en la red del lab |
| **C** · Todo en la red del lab | La Pi como cliente del Wi-Fi del lab (se pierde su punto de acceso: entrar por la IP que le dé el lab) | Igual que A, con el broker en la laptop |
| **D** · Sin red común (último recurso) | `banco` en el carrito con `t_cambio` = tiempo del brazo; una persona lanza `cambio(...)` en el notebook cuando el carrito se detiene | No es la integración: solo demostración. Declararlo |

Prueba de que el carrito llega al broker (en el contenedor):

```bash
python3 -c "import socket; socket.create_connection(('IP_DEL_BROKER', 1883), 2); print('broker OK')"
```

### R1 · Race Control

Con la opción A, el del profe. Con B/C, el nuestro (`docs/wsl/simon_race_control.md`), con
`GRANPRIX_MQTT_HOST` = IP del broker. Tablero del juez en pantalla y `mosquitto_sub -h IP -t 'granprix/#' -v`
abierto todo el tiempo.

### R2 · Estaciones simuladas en la laptop (para el nivel 2)

```bash
python estacion/brazo_mqtt/estaciones_simuladas.py --broker IP_DEL_BROKER --t-cambio 8
```

---

## Integración

### I1 · Nivel 2: carrito real + MQTT + Race Control + estaciones simuladas

En el carrito (ya sin `banco`):

```bash
ros2 launch capytown_carrito carrera.launch.py broker:=IP_DEL_BROKER vueltas:=1
```

Si el broker del curso pide clave: antes, en esa terminal, `export GRANPRIX_MQTT_CLAVE=...` (la
escribe el equipo; no va al repo). Race Control: crear la tanda con el equipo 5 y pasar a carrera.
El carrito arranca con el turno (o **Iniciar** en su tablero).

Criterio: el tablero del carrito muestra enlace OK y turno; Race Control cuenta 1 vuelta válida.

### I2 · Nivel 3: E1 real

Parar la estación simulada 1 (`--estaciones 2,3,4`) y arrancar la estación del brazo de E1 con
`crear_cambio`. Carrito en E1 **sin cubo** (llega vacío). Criterio: el brazo deja A en la cuna, el
carrito sigue, Race Control cuenta la vuelta.

### I3 · Nivel 4: los 4 brazos

Sin estaciones simuladas. Cubos: A en el almacén de E1, B en E2, C en E3. Criterio: 1 vuelta válida.

### I4 · Nivel 5: 4 vueltas

`vueltas:=4`, almacenes llenos (ver `docs/wsl/diego_estaciones.md`).

---

## Presupuesto de tiempo

Una vuelta ≈ 4 tramos (~25 s cada uno con giro, recta y acople) + 4 cambios del brazo.

| Cambio del brazo | Vuelta | 4 vueltas |
|---|---|---|
| 10 s | ~140 s | ~9 min |
| 30 s | ~220 s | ~15 min |
| 60 s | ~340 s | ~23 min |

Si la tanda es de 12 min, 4 vueltas piden cambios de menos de ~20 s. Con el tiempo real de B2 se
decide: subir velocidades del brazo, o apuntar a 2–3 vueltas válidas.

---

## Si algo falla

Lo que ya nos pasó (marcado ★) y lo que puede pasar mañana.

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| ★ `puente_web`: `Address already in use` (8080) | La Pi se reinició y `capytown-stack.service` levantó `tablero_node` | `liberar_eq05.sh` |
| ★ bag: `/pit/medicion has more than one type` | `pit_real_node` del servicio viejo | `liberar_eq05.sh` |
| ★ El giro cerrado se pasa de 90° / el carrito gira 2,5 vueltas / retrocede girando | Se usa el `/odom` del EKF (IMU en 0) | Confirmar `/odom_eq05` con 1 publicador (`ros2 topic info /odom_eq05 -v`) y `topico_odom: /odom_eq05` |
| ★ `ros2 param get /odom_corrector ...`: `Node not found` | No corre el corrector o la terminal no tiene `ROS_DOMAIN_ID=20` | `echo $ROS_DOMAIN_ID`; el nuestro se llama `odom_corrector_eq05` |
| ★ Saltos en la odometría (metros de golpe) | El ESP32 se reconectó (`docker logs micro_ros_agent`: `delete_client`) o hay 2 correctores | El piloto descarta saltos (`saltos_odom` en el tablero). Si se repite: batería, cable USB del ESP32. Nunca dos correctores al mismo tópico |
| ★ FALLA `giro sin respuesta de /odom` | `/odom_eq05` no cambia al girar | `ros2 topic hz /odom_raw`; si no llega: ESP32 / batería |
| ★ FALLA `sin acople ... (no se ve el tag)` | Carrito no alineado al inicio, tag con otro ID, medidas del dock distintas | Alinear en E1 a ojo y con cinta; C2 en esa cruz |
| ★ El acople retrocede en curva | Rumbo de la cámara (ya no se usa) o el EKF | `rumbo_vision: false`, `/odom_eq05` |
| ★ Batería baja (6,6 V el 7 dic) | — | Cambiar/cargar si baja de ~7,0 V: los motores responden peor |
| ★ Hora de la Pi desfasada | Sin internet al arrancar | C0 (`date`) |
| ★ `scp` falla con la ruta | La tilde de "Andreé" | Copiar primero a `$HOME\Downloads` |
| ★ `No executable found` / `No module named capytown_carrito` | Terminal sin `source entorno.sh` | `source /root/yahboomcar_ws/eq05/entorno.sh` |
| El carrito no arranca con Race Control | Sin turno (`/granprix/turno`), tanda sin el equipo 5, o fase ≠ carrera | Tablero del carrito: enlace y turno; Race Control: tanda con 5 y "carrera" |
| El carrito frena y no sigue: `enlace_perdido` | Se cayó el broker > 1,5 s | Reanudar en el tablero (cuenta como intervención); revisar la red |
| El carrito espera en la cruz y la estación no contesta | La estación no está conectada, o mira otro número `n` | `mosquitto_sub`: ¿llega `granprix/estacion/N/solicitud`? ¿`estado` de la estación N? |
| La estación rechaza (`ok:false`) | Pose fuera de 4 cm / 6°, o brazo que falló | El carrito reintenta solo (2 veces). Ver el log de la estación: dice el motivo |
| `tiempo agotado en INTERCAMBIO` | Cambio > 120 s | Subir `t_intercambio` o acelerar el brazo |
| El brazo no ve el cubo | `POSE_MONITOREO` no apunta a la cuna, luz, tag del cubo tapado | Visor del notebook; ajustar la pose y recalibrar `T_BASE_CAM` |
| La garra cierra vacía | `T_BASE_CAM` u `OFFSET_PICK` | Recalibrar (B1); ajustar `OFFSET_PICK` |
| El brazo choca con el carrito | Aproximación muy baja o cuna fuera de rango | `Z_APROXIMACION_EXTRA` más alto; revisar rango x/y |
| Jupyter: no abre la cámara o el serial | Otro kernel los tiene | Cerrar los otros kernels de ese brazo |
| La estación aparece `OFFLINE` | El notebook se detuvo o perdió la red | Reiniciar la celda de la estación (`est.iniciar()`) |
| Race Control marca al carrito `OFFLINE` | Telemetría callada > 3 s | Red / broker |
| Otro equipo usa la pista con sus tags | IDs repetidos | Coordinar turnos de pista |

## Reglas del día

- **El carrito siempre arranca centrado y derecho en E1, mirando a su tag**: es su referencia de rumbo.
- Alguien con la mano cerca del carrito y otro del brazo en cada prueba. E-STOP en el tablero.
- Un solo `banco` o `carrera` a la vez; nunca los dos. Un solo corrector por tópico.
- Cada intento: bag + video + una línea en la hoja de Ernesto (hora, batería, nivel, resultado).
- Al cerrar: copiar los logs (`scp -r pi@10.42.0.1:/home/pi/yahboomcar_ws/eq05/logs $HOME\Downloads\eq05_logs`).
