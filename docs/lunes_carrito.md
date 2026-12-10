# Lunes 7: carrito en el lab, día de carrera (sin brazo)

Estado al empezar: repo `main` en `16c6616`, sincronizado con GitHub. El paquete pasa **120 pruebas**
en la laptop. **Lo que falta acreditar es todo lo físico:** la visión calibrada con el tag real y
una vuelta real con pits. El brazo no hace falta para nada de esto: `banco` simula las 4 estaciones
y Race Control dentro del carrito.

**Regla del día:** cada bloque tiene una salida concreta. Si un bloque se pasa de su tiempo, se
anota y se sigue con el siguiente, salvo los bloques marcados **BLOQUEA**.

Ruedas levantadas hasta el bloque 3. Alguien siempre listo para levantar el carrito.

## 0. Preparar el carrito (15 min) · BLOQUEA

Laptop en el wifi del carrito. Comandos en PowerShell, desde la carpeta del repo (cada uno pide la
contraseña de `pi`):

```powershell
ssh -t pi@10.42.0.1 "sudo date -u -s @$([DateTimeOffset]::UtcNow.ToUnixTimeSeconds())"
```

```powershell
py carrito/scripts/armar_paquete.py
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

**Salida:** pruebas en verde (120), `/cmd_vel` con 0 publicadores, cámara libre, `/odom` con 1
publicador (si tiene 0, lanzar el bringup como en `jueves_carrito.md` §2) y la hora de la laptop.

**Después de cada reinicio de la Pi (lección del 7 dic):** comprobar que `/odom` lo publica
`odom_corrector` con la calibración de RC-0 (`ros2 param get /odom_corrector wheel_separation` →
0.2106). Si dice `Node not found`, `/odom` viene de otro lado o no viene: lanzar el bringup con
`wheel_params`. Sin eso el giro cerrado se pasa (hubo un giro de 90° que pasó de 180°).

## 1. Visión con el tag real (45 min) · BLOQUEA

Es lo que más riesgo tiene: `vision.yaml` hoy dice **lado 3 cm, centro a 5,5 cm, tag a 38 cm de la
cruz**, con medidas de Simón que nadie confirmó en la pista.

1. **Medir con regla** en la pista (anotarlo aquí):

   | Medida | Valor |
   |---|---|
   | Lado del cuadrado NEGRO del tag (cm) | 6 |
   | Altura del centro del tag sobre el piso (cm) | 5,5 |
   | Distancia cruz → cara del tag (cm), dock 1 | 38 |
   | IDs de los tags E1..E4 (¿1–4 o 0–3?) | E1, E2, E3, E4 (falta el ID numérico: lo da `/tag/estado`) |

   → `vision.yaml` corregido: `lado` 0,03 → **0,06**. Altura y distancia ya coincidían.


   Si algo difiere de `vision.yaml`, corregirlo **antes** de seguir (`lado`, `altura`, `T`,
   `ids_validos`).
2. **En vivo, carrito en la cruz de E1** (contenedor):
   ```bash
   ros2 launch capytown_carrito vision.launch.py calibracion:=/root/yahboomcar_ws/eq05/config/vision.yaml
   ros2 topic echo /tag/estado
   ```
   Con el carrito en la cruz, `dx`, `dy` tienen que salir cerca de 0 y `dth` cerca de 0°. Correr el
   carrito 3 cm a un lado con la mano: `dy` tiene que moverse unos 0,03 con el signo correcto.
3. Si da sesgo: `fase1_vision.md` §4 (4 poses medidas en E1 → `cabeceo`) y §6 (`medir` →
   `FASE 1: CUMPLE`).

**Salida:** `FASE 1: CUMPLE` en E1, o al menos error ≤ 1 cm y ≤ 2° en la cruz.

**Resultado (7 dic, provisional):** el tag de E1 es el ID 1 y se detecta siempre (≈ 400 px en la
cruz). El ajuste en el piso no calza: con fx 1292 un tag de 6 cm a 26 cm debería medir ~300 px, y
el tag se ve sobre el centro (¿cámara inclinada hacia abajo?). La `D` del tablero V2 (k1 = −0,89) no
es creíble. Mientras tanto: `D = 0`, `error_max_px 15`, `en_plano: false` (pose de solvePnP sola).
**Escala (7 dic):** con el carrito en la cruz y 20 y 40 cm atrás (cinta), `dx` daba −10 / −34 /
−58,7 cm: las distancias salían ×1,21. Las dos K (V2 y nominal) dan f ≈ 1066–1071 → `K` con
fx 1066, fy 1071. Queda un desfase constante de −3,9 cm en la cruz (¿carrito no centrado en la
cruz, o tag/cámara a otra distancia?).
**Pendiente:** medir con regla lente → cara del tag, altura de la lente, inclinación de la cámara y
la pose real del carrito en la cruz; con eso se ajustan fx y cabeceo y se vuelve a `en_plano: true`.
**Si a los 45 min no cumple:** avisar. Plan B: el piloto manda la pose nominal sin el acople fino
(hay que escribirlo; lo hago mientras ustedes siguen con el bloque 2).

## 2. Escalas e IMU (20 min)

`jueves_carrito.md` §3: `prueba_tramo` giro ±90 y recta con `k_rumbo` 0 y 2, midiendo con cinta.
No correr junto con el piloto ni el vigilante (publica directo en `/cmd_vel`).

**Salida:** `cd_inicial` y `ca_inicial` en `$EQ05/ws/src/capytown_carrito/config/carrito.yaml`, y la
tabla de desvío lateral con y sin IMU (va al informe).

**Resultado (7 dic):**
- Giro: para 90° comandados la odometría marca 64–76° (≈ 74°) y en el piso tampoco llega a 90°:
  **`ca_inicial: 0.82`**. Límite de la recalibración ampliado a 0,70–1,30 (antes 0,85–1,15 lo
  habría recortado). Simulado con giro real 0,82: 40/40 vueltas válidas con `ca_inicial` 0,82;
  0/40 si se arranca con 1,0.
- IMU: `/imu` llega (13–25 Hz, a veces se corta) pero `angular_velocity` es 0 en x, y, z.
  **`k_rumbo: 0`**: lazo abierto puro en las rectas, sin retención con IMU.
- **Cambio a giro cerrado con `/odom`** (lo que ya funcionó en RC-0 y RC-1: odometría calibrada
  con r = 0,03076 y b_eff = 0,2106, 357° reales contra 361° de `/odom`; giro de 90° con PID a
  1,9°). `giro_odom: true`: el giro termina cuando `/odom` llega al rumbo pedido, mínimo 0,25 rad/s
  por la zona muerta de ~0,2 rad/s, y la recta sostiene el rumbo de `/odom` (`k_rumbo` 2). El acople
  también gira a ≥ 0,25 rad/s en el sitio. Simulado con giro real 0,82, ruido de giro y zona muerta:
  **40/40 vueltas válidas** y 0 reintentos (por tiempo: 17/40). 124 pruebas.
- Probar en el carrito: `prueba_tramo ... -p cerrado:=true` (giro ±90 y recta con `k_rumbo` 2).
- Giro cerrado en el carrito: +90 → 88,8°. Rectas buenas: `/odom` 1,87–1,88 m, lateral 2–4 cm.
- **`/odom` salta** (un solo publicador, `odom_corrector`): una recta marcó −15,6 m y +54°, un
  −90 terminó al instante sin girar. El piloto ahora descarta pasos de más de 15 cm o 30° entre
  mensajes (`saltos_odom` en el resumen). Simulado con saltos: 40/40 con filtro, 1/40 sin él.
  Pendiente: buscar la causa en `/odom_raw` (firmware/ESP32).
- `cd_inicial`: pendiente de medir con cinta (1,0 por ahora).

## 3. Vigilante con las ruedas en el aire (10 min) · BLOQUEA

`jueves_carrito.md` §5: E-STOP enclavado, enlace caído ≤ 1,5 s, piloto colgado 0,3 s, recorte
0,2 / 0,8. **Sin esto no se pone el piloto en el piso.**

**Salida:** los 5 puntos OK y el tiempo de parada sin enlace.

**Resultado (7 dic):** ✅ los 5 puntos OK. Tiempos no medidos con reloj; a la vista, dentro de lo
esperado (≤ 1,5 s sin enlace, 0,3 s sin orden). Para el informe se citan los medidos por Simón
(0,12 s al caer el broker, 0,09 s con roja).

## 4. Primer tramo y vueltas con `banco` (60 min)

Carrito en la cruz de E1. Grabar siempre:

```bash
cd $EQ05/logs && ros2 bag record -o lunes_v1 /odom /imu /cmd_vel /cmd_vel_auto /tag/pose /pit/medicion /pit/calibracion /carrito/estado /carrito/pit /vigilante/estado /estacion/solicitud /estacion/resultado
```

```bash
ros2 launch capytown_carrito banco.launch.py calibracion:=/root/yahboomcar_ws/eq05/config/vision.yaml
```

Tablero en `http://10.42.0.1:8080` → **Iniciar** (o `ros2 topic pub --once /granprix/orden
std_msgs/String "{data: iniciar}"`).

1. **E1 → E2 solo.** Mirar error antes/después del acople, reintentos, tiempo del pit, `cd`/`ca`.
2. **Una vuelta.** El log de `banco` tiene que decir `VÁLIDA`.
3. **Cuatro vueltas** (la tanda completa, ~7–8 min). Anotar tiempo total e intervenciones.

**Salida:** 4 vueltas `VÁLIDA` en `banco`, el bag y los `cd`/`ca` finales (pasarlos a `cd_inicial`
y `ca_inicial` para la carrera).

## 5. Integración con Race Control del curso (cuando lo den)

Solo cuando el profe habilite el broker de la carrera. **No lanzar `banco` y `puente_web` juntos.**

- Preguntar: IP del broker, usuario y clave MQTT (la clave la escribe el equipo en
  `GRANPRIX_MQTT_CLAVE`, no va al repo), IDs de los tags, tanda y hora.
- `carrera.launch.py` con `puente_web` → comprobar en el tablero el enlace, el turno y la telemetría.
- Desenchufar el wifi un segundo con el carrito levantado: el vigilante tiene que frenar y quedar
  enclavado (`enlace_perdido`).

## 6. Antes de la tanda y al cerrar

- Repetir el bloque 0 (hora y `liberar`) si se reinició la Pi.
- Calentamiento (3 min, no cuenta): una vuelta de calibración.
- Traer los logs: `scp -r pi@10.42.0.1:/home/pi/yahboomcar_ws/eq05/logs $HOME\Downloads\eq05_logs`.
  Las fotos pueden tener personas: no se suben a ningún lado.
- Completar en el README la tabla de declaración (IP de la carrera, altura de la cuna) y la
  predicción firmada.

## Problemas del 7 dic y cómo se resolvieron

| Síntoma | Causa | Solución |
|---|---|---|
| `scp ... carrito/capytown_carrito/config/vision.yaml: No such file or directory` | PowerShell no estaba en la carpeta del repo; además `scp` falla con la tilde de "Andreé" | `Copy-Item` a `$HOME\Downloads` y `scp` desde ahí. O escribir el archivo en el contenedor con `cat > ... <<'EOF'` |
| `No module named 'capytown_carrito'` al correr un script | La terminal del contenedor no tenía el entorno | `source /root/yahboomcar_ws/eq05/entorno.sh` en cada terminal nueva |
| `vision_tag` descartaba todo (`id: null`, `descartes` subiendo) | `vision.yaml` viejo en el carrito (cámara y tag a 10 cm) y límite de 1,5 px imposible sin distorsión | `vision.yaml` nuevo, `error_max_px 15`, `en_plano: false`. `diag_vision.py` dice en qué paso se descarta cada foto |
| La `D` del tablero V2 salió k1 = −0,89 y el ajuste en el piso no convergía | Fotos del tablero poco confiables | `D = 0` hasta calibrar con fotos nuevas |
| El acople retrocedía en curva y fallaba en E1 (31 cm) | Las distancias salían ×1,21: fx 1292 mal | Tag a 0, 20 y 40 cm de la cruz → fx 1066, fy 1071 |
| El giro quedaba en ~74° de 90° | El carrito gira menos de lo comandado (patina) | Giro cerrado con `/odom` (`giro_odom: true`), como en RC-0/RC-1 |
| La IMU daba 0 en x, y, z | La IMU no entrega giróscopo | Rumbo de la recta con `/odom` (`k_rumbo` 2) |
| `/odom` saltaba (−15 m, +54°) y la recta se curvaba | Saltos en `/odom_raw` (firmware); un solo publicador | El piloto descarta pasos de más de 15 cm o 30°. Causa pendiente |
| `-p angulo:=-90 -p cerrado:=true` terminó sin girar | El mismo salto de `/odom` | Ídem |
| `No executable found` en `ros2 run` | Terminal con el entorno viejo | `source .../entorno.sh` |
| `Address already in use` en `puente_web` y `/pit/medicion has more than one type` en el bag | La Pi se reinició y `capytown-stack.service` levantó `pit_real_node` (también publica en `/cmd_vel`) | `ssh pi@10.42.0.1 pgrep -af pit_real` → `ssh -t pi@10.42.0.1 sudo kill -9 <PID>`. `pkill` dentro del contenedor no lo alcanza: corre en la Pi |
| `ssh pi@... 'ps aux \| grep ...'` → `command not found` | PowerShell 5.1 rompe las comillas y la Pi lee cada `\|` como comando | Comandos sin tuberías (`pgrep -af nombre`), o el script en base64 |
| `ros2 topic info` seguía mostrando un nodo ya detenido | Caché del daemon de ROS 2 | `ros2 daemon stop` y repetir |
| Ctrl+C dejaba trazas `publisher's context is invalid` | Se publicaba la parada después de cerrar ROS | Corregido en el paquete |
| La Pi se reinicia | Vuelven la hora mal y los nodos viejos | Repetir el bloque 0 y comprobar `pit_real` |

**Dónde va el carrito:** el **centro del carrito** (entre las 4 ruedas) sobre la cruz, mirando de
frente al tag de esa estación. En E1, con el carrito así, E2 queda a su izquierda.

## Pendiente con el brazo (cuando haya acceso)

Nada de lo de arriba depende del brazo. Cuando esté disponible: Sergio mide el tiempo real de un
cambio en E1 y E2, y con eso Diego actualiza el modelo de tiempos de `app_equipo`.

## Visión: la cámara no ve el giro del carrito (7 dic, tarde)

Prueba con el carrito centrado, 5 cm a la izquierda y girado 10° a la izquierda: solvePnP lee
`dth` −2,6 / −11,6 / −9,0° (debía ser 0 / 0 / +10). El tag de 6 cm sale siempre "de frente" a la
cámara: girar y correrse se leen igual. El ajuste en el piso tampoco calza (11–14 px, aun con el
cabeceo de 8,1° medido de las fotos). Eso causaba el retroceso en bucle del acople.

Cambio (`rumbo_vision: false`): del tag se usa solo la **posición** (distancia y dirección, que
sí coinciden con la cinta: 20 y 40 cm atrás → 19,7 y 40,4 cm). El **rumbo** sale de `/odom`: al
inicio se supone el carrito **alineado en la cruz de E1**, y en cada tramo se corrige el error de
`/odom` (~1 % por giro) con la dirección real del recorrido (salida → llegada medida con el tag).
Simulado con un tag "de frente" como el real: 0/40 con el rumbo de la visión, **40/40** con este
cambio (también con saltos de `/odom` y con 2 % de error de giro). 127 pruebas.

**Prueba con banco (7 dic, noche):** pit en E1 OK (pieza A a bordo). Al salir hacia E2 giró ~2,5
vueltas en el sitio con la pose creída quieta (θ −90,0° exacto): `/odom` dejó de cambiar. Ahora el
piloto se queda quieto si `/odom` no llega por 0,5 s (`cortes_odom` en el resumen) y da FALLA "giro
sin respuesta de /odom" si girando 1,5 s `/odom` avanza menos de 8°. 129 pruebas.

## Revisión del avance de Simón (7 dic, noche)

Fuente: `LEEME_ANDREE_EQ05.md` y `CapyTown_EQ05_Entrega_Andree_07dic.zip` (registros de terminal).

- **Causa de los giros que `/odom` no veía:** tras reiniciar la Pi, `/odom` lo publica
  `ekf_filter_node` (robot_localization de Yahboom), que fusiona `/imu/data` con el giróscopo en 0.
  Simón lo encontró y usó `odom_corrector` en `/odom_eq05_prueba` con un remapeo. Ahora nuestro
  paquete lo hace solo: `banco.launch.py` y `carrera.launch.py` lanzan `odom_corrector_eq05`
  (`wheel_params` de RC-0) a **`/odom_eq05`**, sin TF, y el piloto y el tablero leen
  `topico_odom: /odom_eq05`. `prueba_tramo` necesita `-p topico_odom:=/odom_eq05`.
- **Saltos de `/odom`:** el log de `micro_ros_agent` muestra dos reconexiones del ESP32
  (`delete_client` / `create_client`): al reconectar, `/odom_raw` vuelve a empezar. También hubo
  dos `odom_corrector` a la vez. El filtro de saltos del piloto cubre ambos casos.
- **Acople brusco:** las ganancias venían de una simulación sin retardo. Con 0,15–0,3 s entre la
  orden y el movimiento, el acople de antes oscilaba (23/32 y 0/32 vueltas). `acople_suave: true`:
  0,07 m/s y 0,4 rad/s máximo, ganancias más bajas y alineación final a pulsos (gira y espera
  0,5 s). Simulado: 32/32 con 0,15 y 0,3 s de retardo. Con 0,5 s todavía oscila.
- **Cambios de Simón, integrados el 9 dic:** visión continua
  (`solo_cerca: false`), recuadro del tag en el video, `ids_detectados` en `/tag/estado`, panel de
  sincronización en el tablero, argumento `vueltas` en `banco.launch.py`. Revisados: no tocan
  tolerancias ni control.
