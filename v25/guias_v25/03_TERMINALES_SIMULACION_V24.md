# 03 — Ejecutar la simulación V2.4 existente

## Cuántas terminales abrir

Para reproducir la tanda y observarla: **5 terminales (T1, T2, T3, T6, T7)**. El navegador no cuenta como terminal. El mínimo sin monitor web ni diagnóstico simultáneo es 3 (T1, T7, T2). No hace falta T4, T5 ni T8 en esta prueba.

| Terminal | Función | Cuándo queda abierta |
|---|---|---|
| T1 | Simulador Yahboom + RViz | Toda la tanda |
| T2 | Controlador y pruebas | Durante la ejecución |
| T3 | Diagnóstico ROS | Reutilizable para consultas |
| T4 | Mosquitto | Solo laboratorio MQTT o Race Control |
| T5 | Dashboard de demo 8080 | Opcional, no controla V2.4 |
| T6 | Monitor de telemetría 8081 | Durante la tanda |
| T7 | Cámara y detector AprilTag virtual | Toda la tanda |
| T8 | Race Control 8082 | Solo fase 23 |

Abrir cada pestaña de PowerShell normal y ejecutar `wsl -d Ubuntu-22.04`. No compartir procesos entre pestañas. Para todas las terminales ROS usar el mismo entorno de red: `ROS_DOMAIN_ID=0`, `ROS_LOCALHOST_ONLY=1` (laboratorio en una PC). Si el grupo usa otro domain ID, cambiarlo en todas.

## T2 — Comprobaciones previas

```bash
cd ~/robotica/capytown_final
source /opt/ros/humble/setup.bash
source ~/robotica/microrospi5pc/yahboomcar_ws/install/setup.bash
source .venv/bin/activate
export ROS_DOMAIN_ID=0 ROS_LOCALHOST_ONLY=1
python3 -m unittest discover -s pruebas -v
python3 -m carrito.tanda_vision --help
cat evidencias/vision_medium_02/resumen.json
```

Esperado: 182 pruebas OK, argumentos `--simulacion --vueltas --salida --recalibrar --guiado`. No arrancar todavía el controlador.

## T1 — Iniciar simulador

```bash
cd ~/robotica/microrospi5pc
source /opt/ros/humble/setup.bash
source yahboomcar_ws/install/setup.bash
export ROS_DOMAIN_ID=0 ROS_LOCALHOST_ONLY=1
ros2 launch yahboomcar_sim sim.launch.py world:=arena_rc1 noise:=medium autopilot:=false start:=1.0,1.0,-1.570796
```

Dejar abierta. El robot debe aparecer en E1, quieto. Para una primera prueba más simple usar `noise:=none` o `noise:=low`. No activar piloto automático ni teleoperación. Si falla RViz, probar `rviz:=false` solo para diagnóstico.

## T7 — Iniciar AprilTags virtuales

```bash
cd ~/robotica/capytown_final
source /opt/ros/humble/setup.bash
source .venv/bin/activate
export ROS_DOMAIN_ID=0 ROS_LOCALHOST_ONLY=1
python3 -m carrito.tags_virtuales --simulacion
```

Dejar abierta. El renderizador utiliza pose del simulador para sintetizar imágenes; la detección produce las poses que consume el controlador. No es la cámara real del carrito.

## T3 — Verificar tópicos antes de mover

```bash
source /opt/ros/humble/setup.bash
export ROS_DOMAIN_ID=0 ROS_LOCALHOST_ONLY=1
ros2 node list
ros2 topic list
ros2 topic info /cmd_vel
ros2 topic echo /odom --once
ros2 topic echo /imu/data_raw --once
ros2 topic echo /granprix/sim/tag_pose/e1 --once
```

El `/cmd_vel` debe tener cero publicadores antes de iniciar T2, con el simulador suscrito. Si hay otro controlador o teleop, detenerlo. Si algún echo no recibe nada, cancelar con Ctrl+C y revisar T1/T7 antes de iniciar el movimiento. Para medir frecuencia: `ros2 topic hz /odom` (Ctrl+C para salir).

## T6 — Monitor web de telemetría

```bash
cd ~/robotica/capytown_final
source /opt/ros/humble/setup.bash
source .venv/bin/activate
export ROS_DOMAIN_ID=0 ROS_LOCALHOST_ONLY=1
python3 -m web.en_vivo --puerto 8081 --salida evidencias/ros_repro_01
```

En Chrome/Edge de Windows abrir `http://localhost:8081/`. El monitor es de solo lectura. Si la carpeta ya existe, usar `ros_repro_02` u otra nueva. Guarda `sensores.csv` y `origen.json`, no videos. Dejar abierto mientras corre la tanda.

## T2 — Ejecutar controlador (primera vuelta de prueba)

Volver a T2, con el entorno de la comprobación inicial:

```bash
cd ~/robotica/capytown_final
python3 -m carrito.tanda_vision --simulacion --vueltas 1 --recalibrar --guiado --salida evidencias/vision_repro_01
```

Esperado: FIN, 1 vuelta, 4 intercambios. Si no termina, conservar logs y diagnosticar; no declarar éxito. La aleatoriedad de ruido no tiene semilla expuesta en el launch inspeccionado, por lo que no se garantizan resultados idénticos.

Mientras corre, en T3 se puede consultar:

```bash
ros2 topic info /cmd_vel
ros2 topic echo /cmd_vel --once
```

Debe haber un solo publicador de mando durante esta versión. No publicar comandos desde T3.

## T2 — Leer resultados y pasar a cuatro vueltas

```bash
cat evidencias/vision_repro_01/resumen.json
cat evidencias/vision_repro_01/pits_vision.csv
ls -lh evidencias/vision_repro_01
```

Si finaliza correctamente, detener T6, T7 y T1 con Ctrl+C (primero asegurarse de que T2 terminó). Reiniciar T1 con la pose inicial, T7 y T6 con nueva salida `evidencias/ros_repro_02`. Volver a T2 y ejecutar:

```bash
python3 -m carrito.tanda_vision --simulacion --vueltas 4 --recalibrar --guiado --salida evidencias/vision_repro_02
```

Luego:

```bash
cat evidencias/vision_repro_02/resumen.json
cat evidencias/vision_repro_02/pits_vision.csv
cat evidencias/vision_repro_02/calibracion_vision.csv
wc -l evidencias/vision_repro_02/*.csv
```

Esperado FIN, 4/4, 16/16. Revisar errores y tiempos. Parar monitor T6 para cerrar CSV; si se quiere comparar posición de retorno, T3 `ros2 topic echo /sim/pose --once` solo para evaluación. Nunca alimentar la navegación con ground truth. Apagar T7/T1 al terminar. No sobrescribir `vision_medium_02` ni otras evidencias históricas.

## T5 — Dashboard de demostración (opcional, independiente)

```bash
cd ~/robotica/capytown_final
source .venv/bin/activate
python3 -m web.tablero --puerto 8080 --velocidad 10
```

Abrir `http://localhost:8080/`. Es una reproducción virtual y no la tanda ROS en directo. Puede cerrarse con Ctrl+C. El monitor de T6 es el que observa ROS.

## Registro de incidencias

- `ModuleNotFoundError: rclpy`: comprobar Python 3.10, source Humble y venv `--system-site-packages`.
- `Package 'yahboomcar_sim' not found`: reconstruir en 02 y source de `install/setup.bash`.
- DDS/SHM: si hay mensajes y datos válidos, investigar antes de intervenir; si no hay datos, detener todos los procesos, desde PowerShell `wsl --shutdown`, abrir Ubuntu y repetir. No borrar indiscriminadamente `/dev/shm`.
- Puerto en uso: `ss -ltnp | grep -E ':8080|:8081|:8082|:1883'`. Identificar proceso y cerrarlo desde su terminal; no matar procesos desconocidos.
- Si el controlador falla, guardar carpeta de evidencias y salida completa. No reducir tolerancias ni forzar éxito.


## Actualización de traspaso — 2026-12-02

Comando real nuevo desde capytown_final: `python -m carrito.tanda_integrada` (IPC). Variante `python -m carrito.tanda_integrada --mqtt-laboratorio` (pendiente de ejecución en WSL). Lanzador equivalente: `bash scripts/ejecutar_integracion_virtual.sh`. No es launch ROS 2; no publica mandos.
