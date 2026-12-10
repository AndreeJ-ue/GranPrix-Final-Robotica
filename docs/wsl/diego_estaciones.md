# Diego · Estaciones de los brazos por MQTT (antes del lab)

**Objetivo:** que mañana las 4 estaciones (E1–E4) corran el programa de estación en el JupyterLab de
cada brazo y respondan al carrito. Hoy lo ensayas en WSL sin brazos; mañana lo pasas a los Jetson con
Sergio.

**Listo cuando:** (1) pasan las 21 pruebas, (2) las 4 estaciones simuladas completan una vuelta con el
carrito simulado, y (3) tienes escrito, por estación, qué cubos van en el almacén y dónde se dejan.

## 1. Pruebas

```bash
cd ~/GranPrix-Final-Robotica && git pull
pip install paho-mqtt pytest
python3 -m pytest estacion/brazo_mqtt/tests        # 21 passed
```

Leer `estacion/brazo_mqtt/README.md` (5 min): qué hace cada estación y cómo se arranca en JupyterLab.

## 2. Ensayo con broker

Terminal 1: `mosquitto -v` (o el broker de Simón, si ya lo tiene).
Terminal 2: `mosquitto_sub -h localhost -t 'granprix/#' -v`.
Terminal 3:

```bash
cd estacion/brazo_mqtt && python3 estaciones_simuladas.py --broker localhost --t-cambio 8
```

Terminal 4, sin Race Control (autorización a mano, mensajes retenidos):

```bash
T=$(date +%s)
mosquitto_pub -h localhost -r -t granprix/carrera/estado -m "{\"v\":1,\"ts\":$T,\"tanda\":\"PRUEBA\",\"fase\":\"carrera\",\"equipos\":[5]}"
mosquitto_pub -h localhost -r -t granprix/eq05/turno -m "{\"v\":1,\"ts\":$T,\"autorizado\":true,\"tanda\":\"PRUEBA\"}"
python3 herramientas/carrera_laptop.py --host localhost --sin-estaciones --vueltas 1 --t-cambio 8
```

Debe terminar en `VUELTA 1` y `FIN`. Probar también lo que falla:

| Prueba | Cómo | Qué debe pasar |
|---|---|---|
| Estación apagada | Ctrl+C en la terminal 3 a mitad de la vuelta | El estado retenido pasa a `OFFLINE` (se ve en `mosquitto_sub`) y el carrito se queda esperando en la cruz |
| Brazo que falla | En Python: `Estacion(n=2, broker="localhost", cambio=lambda p, q: 1/0).iniciar()` (con las otras 3 simuladas) | E2 responde `ok:false`, el carrito reintenta |
| Pieza correcta | Mirar los `resultado` | E1 deja A, E2 deja B, E3 deja C, E4 deja `null` |

Mandar el log de las terminales 3 y 4.

## 3. Mañana con Sergio, en cada brazo

Seguir `estacion/brazo_mqtt/README.md`, "En el JupyterLab del brazo". Por estación:

1. Subir `estacion_brazo.py`, `cambio_sergio.py` y `carrito/scripts/ruedas/paho_mqtt-2.1.0-py3-none-any.whl`.
2. `%pip install paho_mqtt-2.1.0-py3-none-any.whl` (si `import paho.mqtt` falla).
3. Primero **simulada**: `Estacion(n=N, broker="IP", simular=8.0).iniciar()`, y comprobar en
   `mosquitto_sub` que aparece `granprix/estacion/N/estado`.
4. Después con el brazo: `Estacion(n=N, broker="IP", cambio=crear_cambio(globals(), n=N)).iniciar()`.

## 4. Inventario físico (escribirlo hoy, revisarlo mañana)

Para 4 vueltas el carrito pasa 4 veces por cada estación:

| Estación | Necesita en su almacén | Recibe a un costado |
|---|---|---|
| E1 | 4 cubos A | — |
| E2 | 4 cubos B | 4 cubos A |
| E3 | 4 cubos C | 4 cubos B |
| E4 | — | 4 cubos C |

`ANGULOS_ALMACEN` del código de Sergio es **una sola posición**: después de tomar un cubo, alguien tiene
que reponer el siguiente en el mismo lugar (eso cuenta como intervención física si lo ve el juez).
Preguntar mañana al profe si reponer el almacén está permitido. Si no, hay que agregar posiciones de
almacén por vuelta.
