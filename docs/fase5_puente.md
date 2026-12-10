# Fase 5 · Puente MQTT y tablero del equipo

`puente_web` conecta el carrito con Race Control por MQTT y sirve el tablero del equipo en
`http://<ip-del-carrito>:8080`. Lo que decide vive en `core/puente.py`, sin ROS ni broker, y se
prueba en `test_puente.py` contra los modelos pydantic de Race Control: si el contrato del curso
cambia, falla ahí y no en la pista.

## Qué hace

| Del broker | A ROS |
|---|---|
| `granprix/carrera/estado` | `/granprix/estado` (JSON) |
| `granprix/carrera/bandera` (`{"bandera": "roja"}`) | `/granprix/bandera` (`verde` o `roja`, texto) |
| `granprix/eq05/turno` | `/granprix/turno` (JSON) |
| `granprix/estacion/<n>/estado` | `/estacion/estado` (`{"n", "msg"}`) |
| `granprix/estacion/<n>/resultado`, **solo los nuestros** | `/estacion/resultado` (`{"n", "msg"}`) |

| De ROS | Al broker |
|---|---|
| `/estacion/solicitud` | `granprix/estacion/<dock>/solicitud` (QoS 1) |
| `/carrito/evento`, `/carrito/vuelta` | `granprix/eq05/evento`, `/vuelta` (QoS 1) |
| `/carrito/estado` del piloto | `granprix/eq05/telemetria` a 5 Hz (QoS 0), con pose, estado y escalas |

- Un mensaje inválido se descarta y se cuenta (se ve en el tablero); nunca tumba el nodo.
- Solo salen mensajes de nuestro equipo y de los docks 1 a 4.
- La telemetría sale aunque el piloto esté caído, para que Race Control no nos marque OFFLINE;
  en ese caso va sin pose y con `"piloto": false`.

### El enlace y el vigilante (frenar en menos de 1,5 s si se cae el broker)

Que la librería diga "conectado" no basta: si el broker o el WiFi se cuelgan, paho tarda varios
segundos en notarlo. El puente manda una **sonda QoS 1** a `granprix/eq05/conexion` cinco veces
por segundo, y el enlace vale solo si el broker la confirmó (PUBACK) hace menos de 1,0 s (`ack_max`).
`/granprix/enlace` sale a 10 Hz: `True` mientras valga, `False` en cuanto deja de valer. El
vigilante frena **al instante** con un `False`, y a los 1,5 s si el puente mismo se cae.

`granprix/eq05/conexion` también lleva el Last Will (`OFFLINE`, retenido). Race Control no lo lee
(lo probamos con su `interpretar`) y el usuario `carrito05` puede escribirlo según la tabla de
seguridad del contrato.

### Tablero (sección 8 del reto)

Control (Iniciar, Reanudar, Reset carrito, Declarar intervención), E-STOP siempre visible,
Cronometraje, Estaciones, Carrito, Banderas e Intervenciones. Se actualiza a 4 Hz.

**Toda acción salvo Iniciar sale como intervención declarada** (`subtipo: web`, o el que se elija
al declarar). Si `token_http` está puesto en `carrito.yaml`, el navegador lo pide una vez.

## En el carrito

```bash
# clave del broker: variable de entorno, nunca en el yaml ni en el código
export GRANPRIX_MQTT_CLAVE=...
ros2 launch capytown_carrito carrera.launch.py
```

`paho-mqtt` viene en Ubuntu 22.04 como `python3-paho-mqtt` (1.6); el nodo funciona con 1.6 y 2.x.
**No lanzar junto con `banco`**: los dos publican lo mismo hacia el piloto.

## En la laptop: carrera contra el Race Control del profe

`herramientas/carrera_laptop.py` corre nuestro piloto (contra el mundo simulado) y nuestro puente
contra el Race Control real del curso, con 4 estaciones de mentira. No necesita ROS ni WSL.

### Resultado (1 de diciembre, 1 vuelta, intercambio de 5 s)

| Qué | Resultado |
|---|---|
| Vuelta según Race Control | **válida**, 94,0 s, error de pose medio 0,68 cm, 0 intervenciones |
| Mensajes que recibió Race Control | 880, **0 inválidos**, 0 descartados |
| Marcado OFFLINE | nunca |
| Corte del broker → el carrito frena | **~1,1 s** (regla: 1,5 s). Medido el 10 dic en la laptop con el broker **congelado** (sin cerrar la conexión) y la telemetría andando; falta en el carrito |

**Corrección del 10 dic.** El 1 de diciembre se anotó 0,66 s, pero esa prueba no mandaba telemetría.
Con telemetría (QoS 0), `puente_web` tomaba cada envío como confirmación del broker, y con el broker
mudo o el Wi-Fi caído el carrito tardaba **~10 s** en frenar. Ahora solo cuenta el PUBACK de la sonda
(`SondaEnlace` en `core/puente.py`, pruebas en `test_enlace_mqtt.py`). `ack_max` pasó de 0,6 a 1,0 s
para tolerar baches del Wi-Fi sin salir de la regla.

Race Control nos marca `elegible: false` porque solo dimos 1 de las 4 vueltas.

### Cómo repetirla (PowerShell, desde `capytown_eq05_final`)

Hace falta un broker MQTT. Si no hay Mosquitto, sirve `amqtt` (broker en Python) en un entorno
aparte, porque sus versiones chocan con las de Race Control:

```powershell
py -m venv $env:TEMP\broker; & $env:TEMP\broker\Scripts\python.exe -m pip install amqtt
```

La configuración del broker está en `herramientas/broker.yaml` (solo esta máquina, sin clave).

Tres terminales:

```powershell
& $env:TEMP\broker\Scripts\amqtt.exe -c herramientas\broker.yaml
```

```powershell
# Race Control del curso (necesita sus dependencias: pip install pydantic transitions aiomqtt aiosqlite fastapi uvicorn websockets)
cd ..\..\ExFinal\GranPrix\pc-race; $env:PYTHONPATH="src;."; $env:GRANPRIX_CONSOLA="0"; py -m pc_race.main
```

```powershell
# nuestro carrito y 4 estaciones; crea la tanda por la API y al final muestra el ranking
py herramientas\carrera_laptop.py --crear-tanda --vueltas 1
```

El tablero del juez queda en `http://127.0.0.1:8080`. Con `--vueltas 4` es una tanda completa
(~6,5 min). `--solo-corte --esperar-corte 20` es solo la prueba de corte: cerrar el broker con
Ctrl+C y mirar cuándo aparece `enlace PERDIDO`.

## Pendiente

- Probarlo en el carrito: `paho-mqtt` en el contenedor `ros2_dev` y el tablero desde la laptop.
- Preguntar al profe: usuario y clave de `carrito05`, si le sirve que usemos
  `granprix/eq05/conexion` para el Last Will, y si la telemetría puede llevar campos extra
  (el contrato dice que se ignoran).
- Batería en la telemetría: falta saber qué tópico publica el carrito.
