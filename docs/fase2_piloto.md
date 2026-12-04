# Fases 2 y 3 · Piloto: tramos, acople y vueltas en seco

## Cómo funciona una parada

1. **Lazo abierto** (como pide el reto): giro `φ/ca` y recta `L/cd` hasta **15 cm antes** de la cruz.
2. **Entrada guiada por el tag**, sin frenar. Cada lectura resetea `map→odom` y el control polar entra
   de frente. Si el carrito llega muy corrido de lado, primero retrocede para tener espacio.
   La primera lectura recalibra `cd` y `ca`, usando la pose del final del lazo abierto.
3. **Medir quieto**: mediana de 5 lecturas. Si está dentro de 2,4 cm y 3,6° (más estricto que los
   4 cm y 6° del supervisor), manda la solicitud. Si no, reintenta (máx. 2; no es intervención).
4. **Estación**: espera `CAMBIANDO` y luego el resultado. Un rechazo vuelve a acoplar.
5. Tras E4 manda la `vuelta` con `t_inicio` justo antes de la solicitud en E1 y `t_fin` al
   resultado de E4, como la valida Race Control.

Toda la lógica está en `core/logica_piloto.py`, sin ROS. `core/mundo.py` la prueba con un carrito
simulado (escalas reales desconocidas, ruido, odometría con deriva, tag con ruido), estaciones como
el supervisor del curso y las reglas de vuelta de Race Control.

## Resultados en simulación (20 carreras por caso, intercambio de 5 s)

| Caso | Tandas completas | Vueltas válidas | Reintentos | Pit más largo | Vuelta media |
|---|---|---|---|---|---|
| Escalas del simulador del reto (+1 %, −1,2 %) | 20/20 | 80/80 | 0 | 9,8 s | 93,5 s |
| Escalas malas (+3 %, −4 %) | 20/20 | 80/80 | 16, todos en la 1.ª vuelta | 19,1 s | 95,6 s |

- Error de llegada medio 1,7 cm antes del acople y 0,8 cm después (máx. 1,6 cm).
- La recalibración converge a la escala real (`cd` 1,010 contra 1,01; `ca` 0,984 contra 0,988).
- **Recomendación:** usar el calentamiento (3 min, no cuenta) para una vuelta de calibración y
  arrancar la tanda con `cd_inicial` y `ca_inicial` en `carrito.yaml`.

Lo que se corrigió gracias a la simulación:

| Problema | Arreglo |
|---|---|
| Frenar en la cruz y corregir después obligaba a retroceder ~14 cm: agotaba los reintentos | El tramo termina 15 cm antes y la entrada final la guía el tag |
| El acople giraba a ciegas antes de la primera lectura: `ca` convergía a 0,955 (real 0,988) | Recto y despacio hasta la primera lectura; recalibrar con la pose del fin del lazo |
| La maniobra frenaba justo en el borde de la tolerancia y el ruido la sacaba (FALLA 2 de 5) | Histéresis: se detiene a ≤ 1 cm y 2°, se acepta hasta 2,4 cm y 3,6° |
| Con 12 cm de error lateral el control polar giraba 60° y perdía el tag | Retroceso proporcional al error lateral |
| La lectura del tag se asociaba con la odometría de cuando **llegaba**, no de cuando se tomó la foto | Historial de odometría (2 s) e interpolación al instante de la foto; lecturas de más de 0,30 s se descartan |
| Un turno retenido de una tanda vieja podía arrancar el carrito | Permiso = turno autorizado **para la tanda en curso** |

### Lecturas viejas y permiso por tanda (tomado de la memoria de Simón, V2.4)

En la simulación de Simón, la latencia de 240 ms de los tags hacía fallar el acople. Su arreglo fue
descartar lecturas de más de 0,30 s y usar la odometría del instante de la foto (máx. 0,06 s de
diferencia). Lo mismo, en nuestro piloto:

- `vision_tag` sella `/tag/pose` con la hora de la **foto** (`time.time()` al capturarla).
- `piloto` guarda la odometría con su hora; `LogicaPiloto.tag` descarta si la edad pasa de
  `edad_max_tag` (0,30 s) y asocia la odometría interpolada al instante de la foto (`desfase_odom` 0,06 s).
  Los descartes salen en `/carrito/estado` → `"tags_descartados"`.

Simulación, 8 tandas por caso:

| Latencia foto → piloto | Odometría de la foto (ahora) | Odometría de llegada (antes) |
|---|---|---|
| 0 ms | 32/32 vueltas, 0 reintentos | 32/32, 0 reintentos |
| 150 ms | 32/32, 0 reintentos, pit máx 10,1 s | 32/32, **42 reintentos**, pit máx 20,4 s |
| 250 ms | 32/32, 0 reintentos | **0/8 tandas terminan** |

**Permiso:** el turno va retenido en el broker. Ahora el carrito solo arranca y se mueve si
`turno.autorizado` es verdadero, `turno.tanda` es la tanda de `carrera/estado`, la fase es carrera o
roja y el equipo está en la tanda. Si el permiso cae a mitad de carrera, se detiene con los relojes
congelados (como en roja) y sigue si vuelve **para la misma tanda**. Si empieza otra tanda, pasa a FALLA.

## Estaciones compartidas: 5 equipos por tanda

Los 5 carritos comparten las 4 cruces y el turno es por orden de llegada. El carrito **no puede leer**
`granprix/estacion/<n>/turno` (ACL del contrato), así que la ocupación se deduce del estado:

- **`CAMBIANDO` o `LISTA` sin solicitud nuestra = otro carrito en la cruz.** En la recta, el piloto
  frena a `cola` (45 cm) de la cruz en `EN_COLA`, con el reloj del tramo congelado, y sigue al liberarse.
- **`CAMBIANDO` es nuestro** solo si la estación cambia a ese estado después de nuestra solicitud.
- **Rechazo sin nuestro `CAMBIANDO`** = no admitida (turno ajeno): espera en la cruz hasta que la
  estación vuelva a `ESPERANDO`, sin gastar reintentos (máx. 3; luego cuenta como reintento).
- **Punto ciego:** mientras otro carrito acopla, la estación está en `ESPERANDO` igual que si nos
  esperara. Lo cierra el turno de la estación (`leer_turno_estacion: true` en `puente_web`, si el profe
  lo habilita) o un freno con lidar en el vigilante (por probar).

Simulación con otros equipos (12 tandas, 2 llegadas por estación y minuto): sin cola, 8 de 12 tandas
entran a una cruz ocupada; con cola, 0 de 12, 48/48 vueltas válidas y ~10 s más por tanda. Con la fase
de acople del otro alargada a 10 s, la cola por estado choca en 10 de 12 y con el turno en 0.

## Cambio respecto al lazo abierto del reto: retención de rumbo con la IMU

El profe permite corregir en lazo cerrado si se documenta qué cambió y cómo (2 de diciembre). Esto es lo único que cambia:

| Qué | Lazo abierto del reto | Ahora |
|---|---|---|
| Giro del tramo | `φ/ca` a velocidad constante | **Igual** |
| Recta | `L/cd` a `v` constante, `w = 0` | `L/cd` a `v` constante, con **`w = k·(θ_inicio + φ − θ_IMU)`** recortado a ±0,15 rad/s |
| Rumbo `θ_IMU` | — | Integral del giróscopo z, menos el sesgo que se estima con el carrito quieto (pits) |
| Recalibración de `ca` | Rumbo medido con el tag al llegar | Giro medido por la IMU al terminar el giro (con la retención, el rumbo de llegada ya no depende de `ca`) |
| Recalibración de `cd` | Distancia medida con el tag | **Igual** |
| Acople final | Guiado por el tag | **Igual** |

- **Código:** `core/logica_piloto.py` (`imu`, `_rumbo`, `_quieto`, `_llegada`).
- **Parámetros** (`config/carrito.yaml`, nodo `piloto`):
  - `k_rumbo: 2.0` (con `0` vuelve al lazo abierto puro);
  - `w_rumbo_max: 0.15`;
  - `topico_imu: /imu`.
- **Solo usa `w`.** El carrito es diferencial (4 motorreductores, sin mecanum), así que `linear.y` no hace nada.
- **Seguridad:** si el giro medido por la IMU no está entre el 70 % y el 130 % del comandado, la corrección se apaga sola y el carrito sigue en lazo abierto. Eso cubre una IMU montada al revés, un tópico equivocado o un giróscopo muerto. Queda visible en `/carrito/estado` → `"imu"`.

Simulación: 20 tandas por caso. "Deriva" es el giro espurio de un carrito que tira a un lado al avanzar; 0,01 rad/s son unos 11° en una recta de 2 m. El sesgo del giróscopo es de 0,004 rad/s.

| Deriva en recta | IMU | Tandas FIN | Vueltas válidas | Reintentos | Error en la cruz antes del acople (medio / máx) | Pit máx |
|---|---|---|---|---|---|---|
| 0 | no | 20/20 | 80/80 | 0 | 1,9 / 9,0 cm | 9,7 s |
| 0 | sí | 20/20 | 80/80 | 0 | 0,9 / 3,7 cm | 9,1 s |
| 0,01 rad/s | no | 19/20 | 77/80 | 36 | 12,5 / 20,1 cm | 19,6 s |
| 0,01 rad/s | sí | 20/20 | 80/80 | 0 | 1,3 / 3,1 cm | 9,4 s |
| 0,02 rad/s | no | **0/20** (no ve el tag) | 0/80 | — | — | — |
| 0,02 rad/s | sí | 20/20 | 80/80 | 0 | 2,1 / 4,5 cm | 9,5 s |

**En el carrito, el jueves:** primero medir la deriva real. Una recta de 2 m con `k_rumbo: 0` y otra con `2.0`, comparando el desvío lateral con una cinta. Esa comparación va al informe.

## Vigilante y pausa del piloto

`core/vigilancia.py` (pruebas en `test_vigilancia.py`) decide si la orden del piloto llega a `/cmd_vel`. Para en estos casos:

- **E-STOP:** queda enclavado; solo lo libera `reanudar`, no la reconexión.
- **Enlace perdido:** si el broker se cae (o el puente calla 1,5 s) después de haber estado bien, queda enclavado como `enlace_perdido` aunque vuelva; hace falta `reanudar` (4 dic). La bandera roja, en cambio, sigue sola al volver la verde.
- **Bandera roja.**
- **Sin broker:** el enlace en False frena al instante. Si el puente se calla, frena a los 1,5 s.
- **Piloto colgado:** sin orden durante 0,3 s.

Además, recorta a 0,20 m/s y 0,8 rad/s.

El vigilante publica el motivo en `/vigilante/estado`, y el piloto **congela sus relojes** mientras dura. Sin eso, un tramo en lazo abierto, que es por tiempo, daba por recorrida la distancia mientras las ruedas estaban frenadas.

## En el simulador de V2.5 (RViz)

El mismo piloto corre en el simulador Yahboom de V2.5. El nodo `adaptador_sim` pasa los tags virtuales (`/granprix/sim/tag_pose/eN`, pose en el circuito) a `/tag/pose` en el marco de cada dock. La IMU del simulador está en `/imu/data_raw`.

```bash
# T1: simulador (guía 03 de V2.5). T2: python3 -m carrito.tags_virtuales --ros   (NO tanda_vision)
# T3, con este paquete compilado en el workspace del simulador:
ros2 launch capytown_carrito simulador.launch.py                       # estaciones con banco
ros2 launch capytown_carrito simulador.launch.py mqtt:=true broker:=127.0.0.1   # con broker y Race Control
ros2 topic pub --once /granprix/orden std_msgs/String "{data: iniciar}"
```

Con `mqtt:=true`, Race Control tiene que tener al **equipo 5** en la tanda. Las estaciones virtuales tienen que responder en `granprix/estacion/N/solicitud` → `granprix/estacion/N/estado` y `resultado`, no en `laboratorio/v25/...`.

## En el carrito: vueltas sin Race Control ni brazos

El nodo `banco` simula Race Control y las 4 estaciones dentro del carrito (reemplaza a `puente_web`).

```bash
# en el contenedor ros2_dev, con el bringup corriendo (/odom):
ros2 launch capytown_esan bringup.launch.py wheel_params:=/root/yahboomcar_ws/src/capytown_esan/config/wheel_params.yaml
# otra terminal, con el carrito en la cruz de E1:
source /root/yahboomcar_ws/eq05/entorno.sh
ros2 launch capytown_carrito banco.launch.py calibracion:=/root/yahboomcar_ws/eq05/config/vision.yaml
ros2 topic pub --once /granprix/orden std_msgs/String "{data: iniciar}"
# parar: Ctrl+C, o
ros2 topic pub --once /granprix/orden std_msgs/String "{data: estop}"
```

El log del `banco` dice si cada vuelta sería válida para Race Control. `/carrito/pit` publica una
fila de `pits.csv` por parada (error antes y después, reintentos, tiempo, escalas).

**Antes de la primera vuelta real:** la visión tiene que estar calibrada (fase 1). Sin eso, el
ajuste en el piso descarta las lecturas y el carrito se queda en FALLA por "no se ve el tag".

## Pendiente

- Buscar el tag girando ±10° si no se ve al llegar (hoy cuenta como reintento).
- Vuelta de calibración en el calentamiento y guardado automático de `cd` y `ca`.
