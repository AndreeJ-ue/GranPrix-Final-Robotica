# 04 — Fase 23: Race Control y pruebas MQTT

Este es el siguiente trabajo. El juez ya está en `~/robotica/GranPrix-main/GranPrix-main/pc-race`. El README y `pyproject.toml` exigen Python >=3.12. No está integrado aún con `tanda_vision.py`. Todas las pruebas de este documento son locales y sin hardware.

## Terminales y puertos

| Terminal | Función |
|---|---|
| T4 | Mosquitto local de prueba |
| T8 | Juez oficial, servidor web |
| T2 | Cliente sintético y consultas HTTP |
| T3 | Suscriptor MQTT opcional |

**3 terminales mínimas**, 4 si se observan mensajes al mismo tiempo. Detener T1/T7/controlador de movimiento para estas pruebas. T5 y T6 pueden estar cerradas. Propuesta de puertos: broker 1883, juez 8082 (su defecto es 8080), demo 8080, telemetría 8081.

## T8 — Crear entorno Python 3.12 (una sola vez)

Abrir PowerShell normal `wsl -d Ubuntu-22.04`. No activar venv ROS en esta pestaña. Instalar uv si no existe (documentación: https://docs.astral.sh/uv/getting-started/installation/ y https://docs.astral.sh/uv/guides/install-python/):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv --version
uv python install 3.12
cd ~/robotica/GranPrix-main/GranPrix-main/pc-race
uv venv --python 3.12 .venv-race
source .venv-race/bin/activate
python --version
uv pip install --python .venv-race/bin/python -e '.[dev]'
python -m pytest -v
which pc-race
```

Esperado Python 3.12.x dentro de `.venv-race`, no necesariamente `python3.12` global. No cambiar el intérprete del sistema. Si ya existe `.venv-race`, activarlo y comprobar su versión antes de recrear. Guardar salida de pytest y no afirmar un número de tests hasta ejecutarlos. Si se desea: `ruff check src contrato tests` y `mypy src contrato`.

## T4 — Arrancar Mosquitto de laboratorio

```bash
which mosquitto mosquitto_pub mosquitto_sub
ss -ltnp | grep ':1883' || true
```

Si ya hay broker local que funciona, usarlo o parar ese servicio intencionalmente para una instancia limpia (no duplicar). Para laboratorio propio sin credenciales, crear configuración solo loopback:

```bash
mkdir -p ~/robotica/laboratorio_mqtt
cat > ~/robotica/laboratorio_mqtt/mosquitto-local.conf <<'CONF'
listener 1883 127.0.0.1
allow_anonymous true
persistence false
CONF
mosquitto -c ~/robotica/laboratorio_mqtt/mosquitto-local.conf -v
```

Dejar T4 abierta. Este broker sin credenciales nunca debe exponerse a la red del evento. Si el servicio del sistema ocupa 1883, detenerlo solo si es tu PC de laboratorio (`sudo service mosquitto stop`), o usar otro puerto y cambiar todos los clientes que lo permitan. El laboratorio MQTT propio usa 1883.

## T2 — Verificar MQTT, luego probar el laboratorio de nuestro proyecto

```bash
mosquitto_pub -h 127.0.0.1 -t laboratorio/prueba -m 'OK'
cd ~/robotica/capytown_final
source /opt/ros/humble/setup.bash
source .venv/bin/activate
python3 -m carrito.comunicacion_mqtt --mqtt
```

Esperado `OK MQTT: E2 A -> B; 3 clientes; broker local; sin hardware`. Este laboratorio publica sus propios controles; ejecutarlo **antes** de iniciar el juez. Para aislar estados retenidos, reiniciar el broker temporal T4 con Ctrl+C y el mismo comando antes de la prueba oficial.

## T8 — Arrancar juez oficial

Si la terminal se cerró, entrar de nuevo en WSL y activar `.venv-race`. Configurar puerto, broker y ledger local único:

```bash
cd ~/robotica/GranPrix-main/GranPrix-main/pc-race
source .venv-race/bin/activate
export GRANPRIX_MQTT_HOST=127.0.0.1
export GRANPRIX_MQTT_PORT=1883
export GRANPRIX_MQTT_USUARIO=racecontrol
unset GRANPRIX_MQTT_CLAVE GRANPRIX_API_TOKEN
export GRANPRIX_API_HOST=127.0.0.1
export GRANPRIX_API_PORT=8082
export GRANPRIX_CONSOLA=0
mkdir -p ~/robotica/laboratorio_mqtt
export GRANPRIX_LEDGER="$HOME/robotica/laboratorio_mqtt/ledger_$(date +%Y%m%d_%H%M%S).sqlite3"
pc-race
```

Alternativa existente: `python -m pc_race.main`. Dejar abierto. En Windows navegador: `http://localhost:8082/`; API: `http://localhost:8082/api/docs`. No usar 0.0.0.0 sin autenticación. Si indica desconexión MQTT, revisar T4 antes de seguir.

## T3 — Monitor de mensajes (opcional)

```bash
mosquitto_sub -h 127.0.0.1 -p 1883 -t 'granprix/#' -v
```

Dejar abierto para observar estado, turnos, solicitudes, resultados y telemetría. Ctrl+C al terminar.

## T2 — Probar juez con carritos ficticios

Abrir otra pestaña si T2 sigue con venv ROS; o `deactivate` y activar el de Race Control. No iniciar V2.4 mientras corre este simulador, pues publica datos del mismo equipo.

```bash
cd ~/robotica/GranPrix-main/GranPrix-main/pc-race
source .venv-race/bin/activate
python --version
python simulador_carritos.py --host 127.0.0.1 --port 1883 --carritos 1 --velocidad 20 --prob-intervencion 0 --semilla 1
```

El programa espera fase carrera. En el tablero del juez crear una tanda con equipo 1, sin calentamiento para el laboratorio, y pasar a carrera. Alternativa desde T3 (si no está ocupado monitorizando) o una pestaña temporal:

```bash
curl -fsS http://localhost:8082/api/estado
curl -fsS -X POST http://localhost:8082/api/tanda -H 'Content-Type: application/json' -d '{"equipos":[1],"con_calentamiento":false}'
curl -fsS -X POST http://localhost:8082/api/carrera
```

Usar tablero **o** API, no crear dos tandas. Observar mensajes y ranking; T2 debería mostrar `vueltas cerradas por equipo: {1: 4}` si el cliente termina. Verificar en juez cuántas vueltas aceptó; no asumir que 4 reportadas son 4 válidas. El simulador oficial usa tiempos comprimidos, pieza B genérica, velocidad sintética y no espera confirmación correlacionada: solo prueba el juez, no nuestro carrito ni los límites físicos. La asignación de turnos de estación está pendiente según README del juez.

Cuando termine, consultar `curl -fsS http://localhost:8082/api/estado` y guardar el resultado, capturas y ledger. Finalizar tanda desde tablero o `curl -fsS -X POST http://localhost:8082/api/fin`. Cerrar T2, T3, T8 y T4 con Ctrl+C. No apagar broker mientras haya movimiento salvo una prueba explícita de seguridad en simulación.

## Generar contrato para el desarrollador

En T8, sin necesidad de juez activo:

```bash
cd ~/robotica/GranPrix-main/GranPrix-main/pc-race
source .venv-race/bin/activate
python -m contrato.esquemas
cat contrato/topicos.py
```

Consultar `contrato/modelos.py`. Contiene `StrEnum` de Python 3.11+, por lo que **no copiar/importar directamente esos modelos en Python 3.10** sin adaptar compatibilidad. Puede mantenerse un puente separado o una implementación compatible con pruebas de esquema compartido. No alterar el contrato del profesor unilateralmente.


## Actualización de traspaso — 2026-12-02

Contrato v1 conservado. La nueva variante MQTT solo usa `laboratorio/v25/<id>/...` en 127.0.0.1:18883, nunca tópicos oficiales. Las autorizaciones son internas al modelo ficticio. La reproducción IPC no usa MQTT. No se modificaron los archivos del juez.
