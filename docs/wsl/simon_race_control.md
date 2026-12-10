# Simón · Race Control y broker para la carrera integrada (antes del lab)

**Objetivo:** dejar listo, y ensayado hoy en tu WSL, lo que mañana conecta el carrito con los 4 brazos:
un broker MQTT y Race Control del curso (`vendor/granprix/pc-race`). Si mañana el profe tiene los suyos
funcionando, se usan esos; esto es el plan B, y también sirve para ensayar.

**Listo cuando:** Race Control muestra en su ranking **1 vuelta válida del equipo 5**, con el carrito
simulado y las 4 estaciones de los brazos (simuladas) hablando por MQTT.

## 0. Traer el repo al día

```bash
cd ~/GranPrix-Final-Robotica        # o donde lo tengas clonado
git pull
```

## 1. Broker

En WSL (Ubuntu) con Mosquitto:

```bash
sudo apt install -y mosquitto mosquitto-clients
printf 'listener 1883 0.0.0.0\nallow_anonymous true\n' | sudo tee /etc/mosquitto/conf.d/eq05.conf
sudo systemctl restart mosquitto        # sin systemd: mosquitto -c /etc/mosquitto/conf.d/eq05.conf -v
mosquitto_sub -h localhost -t 'granprix/#' -v      # dejar abierto en una terminal: muestra todo
```

## 2. Race Control (Python 3.12 o más)

```bash
cd vendor/granprix/pc-race
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
GRANPRIX_MQTT_HOST=localhost GRANPRIX_API_HOST=0.0.0.0 GRANPRIX_LEDGER=/tmp/ensayo.sqlite3 pc-race
```

Tablero del juez: `http://localhost:8080`. (Es otro 8080, el del carrito está en la Pi.)

## 3. Las 4 estaciones (brazos simulados) y el carrito simulado

Otra terminal, en la raíz del repo, con `pip install paho-mqtt`:

```bash
cd estacion/brazo_mqtt
python3 estaciones_simuladas.py --broker localhost --t-cambio 8
```

Otra terminal, en la raíz del repo:

```bash
python3 herramientas/carrera_laptop.py --host localhost --sin-estaciones --vueltas 1 --t-cambio 8 \
        --api http://127.0.0.1:8080 --crear-tanda
```

Debe verse: `solicitud E1 ... ESPERANDO ... INTERCAMBIO ... NAVEGANDO` hasta `VUELTA 1` y `FIN`. Las
estaciones dicen `E1: CAMBIANDO ... LISTO ... dejó A`, `E2: ... dejó B`, `E3: ... dejó C`,
`E4: ... dejó None`. Al final `carrera_laptop` imprime el ranking de Race Control: tiene que tener
**1 vuelta válida** para el equipo 5. Mandar captura del ranking y del log.

(Hoy, 9 dic, esto ya corrió con un broker en la laptop **sin** Race Control: la vuelta y las piezas
salen bien. Lo que falta comprobar es que Race Control la cuente.)

## 4. Lo que hay que resolver para mañana

1. **Que el broker sea alcanzable desde la red del lab.** WSL2 usa NAT: la Pi del carrito y los Jetson
   **no** llegan a un broker dentro de WSL. Dos salidas:
   - correr el broker y Race Control **en Windows** (Python 3.12+; broker con `pip install amqtt` y
     `amqtt -c broker_lan.yaml` escuchando en `0.0.0.0:1883`), y abrir el puerto 1883 en el firewall
     de Windows; o
   - WSL con red en espejo: en `C:\Users\<tú>\.wslconfig` poner `[wsl2]` y `networkingMode=mirrored`,
     luego `wsl --shutdown`. Comprobar desde otra PC: `mosquitto_sub -h IP_DE_LA_LAPTOP -t '#'`.
2. **La ruta de red carrito ↔ brazos.** El carrito es un punto de acceso Wi-Fi (`10.42.0.1`); los
   brazos están en la red del lab. La laptop que tenga el broker tiene que estar en **las dos** redes
   (Wi-Fi del carrito + cable o segundo adaptador a la red del lab), o el carrito tiene que entrar a la
   red del lab (cable Ethernet de la Pi al switch del lab). Ver `docs/plan_lab_10dic.md`, bloque 1.
3. Anotar las IP: broker en la red del carrito, broker en la red del lab.

## 5. Mañana en el lab

- Tú: broker + Race Control en la laptop "central" (o confirmar los del profe), `mosquitto_sub` abierto
  todo el tiempo y el tablero del juez en pantalla. Crear la tanda solo con el equipo 5.
- Si se cae algo, mirar primero `mosquitto_sub`: si no hay `granprix/eq05/telemetria`, el carrito no
  llega al broker; si no hay `granprix/estacion/N/estado`, la estación N no llega.
