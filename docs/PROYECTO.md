# CapyTown EQ05 · Documentación del proyecto

GranPrix Delivery Semiautónomo, reto final de Robótica 2026-II (ESAN). Equipo 05.
Estado al 9 de diciembre de 2026. Plan del último día de laboratorio: [plan_lab_10dic.md](plan_lab_10dic.md).

## 1. El reto en una página

- Un carrito (ROSCar, Pi5, ROS 2 Humble en Docker) recorre un cuadrado de 4 estaciones (E1→E2→E3→E4,
  2 m entre cruces). En cada estación se detiene en una cruz, frente a un AprilTag, y un brazo
  JetCobot cambia la pieza que lleva: E1 le deja A, E2 cambia A por B, E3 cambia B por C, E4 retira C.
- **Vuelta válida** (la valida Race Control): pits `ok` en E1, E2, E3 y E4, en orden, dentro de
  `[t_inicio − 1 s, t_fin + 1 s]` de la vuelta. La tanda pide 4 vueltas.
- Las máquinas solo se hablan por **MQTT** (contrato del curso, `granprix/...`); ROS solo dentro de cada
  máquina. Race Control arbitra, cuenta intervenciones y arma el ranking.
- Navegación en lazo abierto con escalas (`φ/ca`, `L/cd`); el profe permite **lazo cerrado documentado**.
- La estación valida la pose que manda el carrito (≤ 4 cm, ≤ 6°) antes de mover el brazo.

## 2. Arquitectura

```
        MQTT (broker en una PC del lab que hace de puente: cable a la red de los brazos y
              Wi-Fi a la red del carrito; o el broker del curso si está disponible)
   ┌───────────────────────────────┬─────────────────────────────────────┐
   │                               │                                     │
 Race Control (pc-race)     Carrito (Pi5, ROS 2)                 Estaciones E1..E4 (JetCobot)
 tanda, turno, bandera      puente_web ⇄ MQTT                    JupyterLab de cada brazo:
 valida vueltas, ranking    piloto, vigilante, vision_tag        estacion_brazo.py + código de Sergio
                            odom_corrector_eq05 (/odom_eq05)     (cámara del brazo ve el cubo)
```

Dentro del carrito:

```
ESP32 --/odom_raw--> odom_corrector_eq05 --/odom_eq05--> piloto <--/tag/pose-- vision_tag <-- cámara
                                                           │  ↕ /estacion/*, /granprix/*  ↕ puente_web ⇄ MQTT
                                                  /cmd_vel_auto
                                                           ↓
                                                      vigilante --/cmd_vel--> YB_Car_Node (motores)
```

## 3. Componentes

### Carrito: `carrito/capytown_carrito` (paquete ROS 2)

| Nodo | Qué hace |
|---|---|
| `piloto` | Máquina de estados de la tanda (ESPERA → ACOPLANDO → ESPERANDO → INTERCAMBIO → SALIENDO → NAVEGANDO). Adaptador de `core/logica_piloto.py` |
| `vision_tag` | Abre la cámara (MJPG 1280×720), detecta el AprilTag 36h11 de la estación, publica `/tag/pose` (frame `dockN`), `/tag/estado` y el video con el tag marcado |
| `vigilante` | Único que publica `/cmd_vel`. Frena con E-STOP (enclavado), bandera roja (sigue solo al volver la verde), sin respuesta del broker en 1,0 s (frena en ~1,1 s y queda enclavado), piloto callado > 0,3 s. Recorta a 0,20 m/s y 0,8 rad/s |
| `puente_web` | MQTT ⇄ ROS según el contrato, sonda de enlace QoS 1, telemetría 4 Hz y tablero de pits en `:8080` |
| `banco` | Race Control y las 4 estaciones simuladas **dentro** del carrito, para probar sin red ni brazos |
| `prueba_tramo` | Giro o recta sueltos para medir el carrito (`cerrado:=true` = como el piloto) |
| `calibrar_vision`, `capturar` | Herramientas de la fase de visión |

Lógica sin ROS en `core/` (se prueba en la laptop): `logica_piloto.py`, `acople.py`, `planificador.py`,
`calibracion.py`, `geometria.py`, `vision.py`, `contrato.py`, `puente.py`, `vigilancia.py`, `fsm.py`, y
`mundo.py`, un carrito simulado que reproduce lo que vimos en el real (ver §6).

Launch: `banco.launch.py` (vueltas con estaciones simuladas, sin MQTT) y `carrera.launch.py` (con MQTT,
`broker:=IP`). Los dos levantan su propio `odom_corrector_eq05`.

### Estaciones: `estacion/`

| Carpeta | Qué es |
|---|---|
| `brazo_mqtt/` | **Lo que corre mañana en los brazos.** `estacion_brazo.py` (la estación por MQTT) y `cambio_sergio.py` (E1 deja, E2/E3 cambian, E4 retira, con las funciones de Sergio). Ver su README |
| `lab_brazo/` | Código del brazo de Sergio: calibración cámara→brazo y cambio de cubo (`sergio_0712_notebook.txt`, versión del 7 dic) |
| `app_equipo/` | `EstrategiaCambio.cambiar(pose, pieza_trae)` para el supervisor del curso, que nunca se publicó. Queda como referencia |
| `jetcobot_virtual/` | Simulación del brazo de Diego (inventarios, 16 cambios, visión offline) |

### Herramientas: `herramientas/`

- `carrera_laptop.py`: carrera en la laptop, sin ROS: nuestro piloto y puente contra Race Control real.
  `--sin-estaciones` deja las estaciones a `estacion/brazo_mqtt`.
- `broker.yaml` (solo esta máquina) y `broker_lan.yaml` (alcanzable desde la red), para `amqtt`.
- `tablero_demo.py`: el tablero del carrito contra el mundo simulado.

## 4. Cómo funciona una parada

1. **Tramo:** giro **cerrado con `/odom_eq05`** hasta el rumbo pedido (mínimo 0,25 rad/s por la zona
   muerta) y recta sosteniendo el rumbo de `/odom_eq05`, hasta 15 cm antes de la cruz.
2. **Entrada guiada por el tag:** cada lectura da la posición del tag respecto al carrito; el rumbo sale
   de la odometría (la cámara no lo ve bien, §6). En la primera lectura del tramo se corrige el error de
   rumbo acumulado de la odometría con la dirección real del recorrido.
3. **Acople suave:** retroceso si hace falta espacio y control polar a ≤ 0,07 m/s y ≤ 0,4 rad/s;
   alineación final a pulsos.
4. **Medir quieto** (mediana de 5 lecturas). Dentro de 2,4 cm y 3,6° pide el cambio; si no, reintenta (2).
5. **Estación:** espera `CAMBIANDO` y el `resultado` (hasta `t_intercambio`, 120 s). Tras E4 publica la vuelta.

## 5. Configuración que importa (`config/carrito.yaml`, `config/vision.yaml`)

| Parámetro | Valor | Por qué |
|---|---|---|
| `topico_odom` | `/odom_eq05` | El `/odom` del bringup es un EKF que fusiona una IMU con giróscopo en 0 |
| `giro_odom`, `k_rumbo` | true, 2.0 | El carrito gira ~0,82 de lo comandado y varía ±6° |
| `rumbo_vision` | false | La cámara lee el tag siempre "de frente" |
| `acople_suave` | true | El carrito real tarda en responder; con las ganancias de antes oscilaba |
| `t_intercambio` | 120 s | El cambio del brazo real tarda mucho más que 12 s |
| `v`, `w`, `pre_dock` | 0,10 m/s, 0,5 rad/s, 0,15 m | |
| `vision.yaml` | tag 6 cm, centro a 5,5 cm, cruz→tag 38 cm, cámara 12 cm adelante y 8 cm de alto, fx 1066 / fy 1071, D = 0, `en_plano: false`, `error_max_px: 15` | Medido en el lab el 7 dic |
| Odometría (`wheel_params.yaml` de RC-0) | r = 0,03076 m, b_eff = 0,2106 m | Calibrada en RC-0: 357° reales contra 361° |

## 6. Lo que aprendimos del carrito real (3–7 dic)

| Hallazgo | Evidencia | Qué se hizo |
|---|---|---|
| El tag mide 6 cm (no 3) | Regla en la pista | `lado: 0.06` |
| La focal estaba mal | Tag a 0, 20 y 40 cm: distancias ×1,21 | fx 1066, fy 1071 (las dos K disponibles coinciden) |
| La cámara no ve el giro del carrito | Corrido 5 cm y girado 10° se leen igual | Del tag solo la posición; rumbo de la odometría |
| El carrito gira 0,82 de lo comandado, ±6° | `prueba_tramo` | Giro cerrado con odometría (RC-1: 88,1° con PID) |
| La IMU da 0 en los tres ejes | `ros2 topic echo /imu` | No se usa |
| Tras reiniciar la Pi, `/odom` es un EKF que no ve los giros | `ros2 topic info /odom -v` → `ekf_filter_node` (registro de Simón) | Corrector propio a `/odom_eq05` |
| Saltos y cortes de odometría | −15 m en una recta; `micro_ros_agent` con reconexiones del ESP32 | Filtro de saltos, pausa sin odometría, FALLA si al girar no avanza |
| Zona muerta de giro ~0,2 rad/s | RC-1 | Mínimo 0,25 rad/s en el giro y en el acople |
| Batería 7,5 → 6,6 V en una tarde | Tablero | Cargar antes; cambiar bajo ~7,0 V |
| Servicio viejo `capytown-stack` vuelve en cada reinicio | Puerto 8080 ocupado, `/pit/*` con otro tipo | `liberar_eq05.sh` |

## 7. Pruebas

| Dónde | Cuántas | Cómo |
|---|---|---|
| Carrito (lógica, visión, contrato, puente, vigilante, piloto en el mundo simulado) | 138 | `cd carrito/capytown_carrito && python -m pytest -q test` |
| Estación del brazo (`brazo_mqtt`) | 21 | `python -m pytest -q estacion/brazo_mqtt/tests` |
| `app_equipo` | 16 | `cd estacion/app_equipo && python -m pytest -q tests` |
| JetCobot virtual (Diego) | 67 | ver `estacion/jetcobot_virtual/LEEME.md` |

Simulación con un carrito como el real (giro 0,82, zona muerta, tag "de frente", saltos de odometría,
0,3 s de retardo en los motores): 4 vueltas válidas en todas las semillas probadas.

Cadena MQTT real (9 dic, en la laptop): broker local + 4 estaciones `estacion_brazo` simuladas + carrito
simulado con nuestro puente → 1 vuelta completa con las piezas correctas. Falta con Race Control.

## 8. Qué está probado y qué no

| | Simulación | Carrito real | Brazo real |
|---|---|---|---|
| Visión (detectar, distancia) | ✅ | ✅ (7 dic) | — |
| Giro cerrado, recta | ✅ | ✅ +90° → 88,8°, recta con 2–4 cm de desvío | — |
| Pit en E1 con `banco` | ✅ | ✅ (7 dic) | — |
| Una vuelta con `banco` | ✅ | ❌ falló por el EKF (ya corregido, sin probar) | — |
| MQTT carrito ↔ estaciones | ✅ (laptop) | ❌ | ❌ |
| Cambio del brazo con su cámara | — | — | 🟡 Sergio, disparado por movimiento |
| Vuelta con Race Control | 🟡 Simón (V2.4, WSL) | ❌ | ❌ |

## 9. Equipo

| Integrante | Rol |
|---|---|
| Andreé | Integración y software del carrito, repositorio, documentación |
| Simón | Puesta en marcha del carrito, Race Control y broker, simulación V2.4/V2.5 |
| Sergio | JetCobot: calibración cámara→brazo y cambio de cubo |
| Diego | Estaciones (inventario, simulación del brazo) y su integración por MQTT |
| Ernesto | Tags, medidas de la pista y la cuna, evidencia |

## 10. Mapa de documentos

| Documento | Para qué |
|---|---|
| [plan_lab_10dic.md](plan_lab_10dic.md) | **Plan del último día**: niveles, pruebas físicas, red, qué hacer si algo falla |
| [wsl/simon_simulador.md](wsl/simon_simulador.md), [wsl/diego_estaciones.md](wsl/diego_estaciones.md) | Ensayos en WSL antes del lab |
| [lab/sergio_brazos.md](lab/sergio_brazos.md), [lab/ernesto_medidas.md](lab/ernesto_medidas.md) | Tareas en el lab |
| [lunes_carrito.md](lunes_carrito.md), [avance_7dic.md](avance_7dic.md) | Lo que pasó el 7 dic, con los números |
| [fase1_vision.md](fase1_vision.md), [fase2_piloto.md](fase2_piloto.md), [fase5_puente.md](fase5_puente.md) | Diseño por fase |
| [roles_y_defensa.md](roles_y_defensa.md) | Qué defiende cada uno |
| `../estacion/brazo_mqtt/README.md` | La estación en el JupyterLab del brazo |
