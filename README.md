# capytown_eq05_final · GranPrix Delivery Semiautónomo

Reto final de Robótica 2026-II, Universidad ESAN. Equipo 05.

**Empezar aquí:** [docs/PROYECTO.md](docs/PROYECTO.md) (documentación completa) y [docs/plan_lab_10dic.md](docs/plan_lab_10dic.md) (plan del último día de laboratorio: carrera integrada carrito + brazos).

| Dato                          | Valor                                                                                                                                                      |
| ----------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Integrantes                   | Guillermo Andreé Julca Del Campo, Diego Andrés Tito Salas, Máximo Simón Contreras Salcedo, Sergio Giovanni Jacobo Jauregui, Ernesto Alonso Anchi Cristóbal |
| Carrito                       | ROSCar Pi5 `roscar9`, tracción diferencial. SSH `pi@10.42.0.1` (wifi del carrito), contenedor `ros2_dev`                                                   |
| Nuestra carpeta en el carrito | `/home/pi/yahboomcar_ws/eq05` (= `/root/yahboomcar_ws/eq05` en el contenedor)                                                                              |
| `ROS_DOMAIN_ID`               | 20 (lo fija el profe)                                                                                                                                      |
| Sensores                      | encoders (`/odom_raw` → nuestro `odom_corrector` → `/odom_eq05`), cámara (AprilTag). La IMU da 0: no se usa                                                |

- **Estado y reparto:** [docs/estado_integracion.md](docs/estado_integracion.md).
- **Último avance (7 dic, carrito real):** [docs/avance_7dic.md](docs/avance_7dic.md); paso a paso del lab en [docs/lunes_carrito.md](docs/lunes_carrito.md).
- **Plan y arquitectura:** [PLAN.md](PLAN.md).
- **Qué hacer en el laboratorio:** primero [docs/viernes_carrito.md](docs/viernes_carrito.md) (hora, instalar, liberar cámara y `/cmd_vel`), luego [docs/jueves_carrito.md](docs/jueves_carrito.md).
- **Brazo:** la estación por MQTT para cada JetCobot en [estacion/brazo_mqtt](estacion/brazo_mqtt/README.md); código de Sergio en [estacion/lab_brazo](estacion/lab_brazo/); simulación de Diego en [estacion/jetcobot_virtual](estacion/jetcobot_virtual/LEEME.md).

## Declaración para el reto

Lo que el README debe declarar. Completar lo marcado antes de la carrera.

| Dato | Valor |
|---|---|
| IP del carrito en la red de la carrera | _(confirmar en el laboratorio; en el wifi propio del carrito es 10.42.0.1)_ |
| Tablero del equipo | `http://<IP del carrito>:8080` (nodo `puente_web`) |
| `ROS_DOMAIN_ID` | 20 |
| Sensores usados | encoders (`/odom_raw` → `odom_corrector` con la calibración de RC-0 → `/odom_eq05`), cámara (AprilTag 36h11 de 6 cm). IMU: no (entrega 0). LiDAR: no |
| Odometría visual | No. La cámara solo mide la pose contra el tag de cada dock y resetea `map→odom` (REP-105) |
| Corrección en lazo cerrado | Sí (permitida por el profe si se documenta): giro y rumbo de la recta cerrados con la odometría; del tag solo la posición. Ver [docs/PROYECTO.md](docs/PROYECTO.md) §4–6 |
| Altura de la cuna | _(medir, entre 9 y 12 cm)_ |

## Estructura

```
carrito/capytown_carrito/     paquete ROS 2 del carrito (lo que corre en la carrera)
  capytown_carrito/core/      lógica pura, sin ROS: piloto, acople, calibración, visión, contrato, puente, vigilancia
  capytown_carrito/*.py       nodos: vision_tag, piloto, vigilante, puente_web, banco, adaptador_sim, prueba_tramo...
  config/carrito.yaml         todos los parámetros de la tanda
  launch/                     carrera, banco (sin Race Control), simulador (RViz de V2.5), vision
carrito/scripts/              armar_paquete.py (laptop) e instalar/verificar en el carrito
estacion/app_equipo/          estrategia de cambio de pieza del JetCobot; la despliega Race Control
v25/                          avance V2.5 de Diego (simulación, Race Control, estaciones virtuales, tablero)
simulador/                    simulador Yahboom + RViz (yahboomcar_sim y yahboomcar_description)
docs/                         guías por fase, estado, plan del grupo
vendor/granprix/              repo del curso github.com/codeplai/GranPrix (submódulo, no se modifica)
evidencia/ prediccion/ informe/   entregables
```

Clonar con el submódulo:

```bash
git clone --recurse-submodules <url del repo>
```

## Pruebas sin ROS (laptop, Python 3.10+)

```bash
pip install numpy opencv-contrib-python pyyaml pytest paho-mqtt
cd carrito/capytown_carrito && python -m pytest -q test        # 138
python -m pytest -q estacion/brazo_mqtt/tests                  # 21
cd estacion/app_equipo && python -m pytest -q tests            # 16
cd v25 && python -m unittest discover -s pruebas               # 196 (V2.5)
```

## En el carrito

Ver [docs/jueves_carrito.md](docs/jueves_carrito.md). En corto:

```powershell
py carrito/scripts/armar_paquete.py        # deja eq05_carrito.tar.gz en Descargas
scp $HOME\Downloads\eq05_carrito.tar.gz pi@10.42.0.1:/home/pi/
ssh pi@10.42.0.1 'tar xzf eq05_carrito.tar.gz && bash eq05_carrito/instalar_eq05.sh'
```

## En el simulador (WSL, Ubuntu 22.04 + ROS 2 Humble)

Instalación: [v25/guias_v25/02_INSTALACION_DESDE_CERO.md](v25/guias_v25/02_INSTALACION_DESDE_CERO.md). El simulador está en `simulador/yahboomcar_ws`. Para correr **nuestro** piloto en él, ver la sección "En el simulador de V2.5" de [docs/fase2_piloto.md](docs/fase2_piloto.md).

## Race Control y broker local

Guía 04 de V2.5: [v25/guias_v25/04_RACE_CONTROL_Y_MQTT.md](v25/guias_v25/04_RACE_CONTROL_Y_MQTT.md). El código del juez es el del submódulo, en `vendor/granprix/pc-race`.

## En las estaciones

El supervisor del curso no se publicó. Cada brazo corre nuestra estación en su JupyterLab: [estacion/brazo_mqtt/README.md](estacion/brazo_mqtt/README.md). `estacion/app_equipo/` queda para el despliegue por SSH del curso, si llega.

## Reglas del repo

- **No subir fotos de la cámara** (pueden salir personas), ni claves, ni bags grandes. El `.gitignore` ya excluye `fotos/`, los bags y los videos.
- La clave MQTT va en la variable `GRANPRIX_MQTT_CLAVE`, nunca en un archivo.
- Cada cambio de código, con sus pruebas pasando.
