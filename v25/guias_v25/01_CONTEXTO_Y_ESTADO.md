# 01 — Contexto técnico y estado de V2.4

## Objetivo del proyecto

GranPrix Delivery Semiautónomo: un carrito Yahboom MicroROS-Pi5 realiza cuatro vueltas por un cuadrado nominal de 2 m de lado. E1 carga A, E2 cambia A por B, E3 cambia B por C, E4 descarga C. Vuelve a E1 vacío. Cuatro vueltas implican 16 intercambios; el retorno final es una comprobación de pose adicional, no un intercambio 17.

El reglamento trabajado establece: hasta 12 min por tanda, al menos 3 vueltas válidas para clasificar, tolerancia de 4 cm y 6°, hasta dos reintentos, objetivo de 10 s por pit (freno a salida), velocidades máximas 0,2 m/s y 0,8 rad/s. Se prioriza la autonomía y las intervenciones se registran. Confirmar el texto definitivo con el profesor; los documentos del curso disponibles en el ZIP detallan el contrato y arquitectura.

## Ubicación de los archivos

```text
~/robotica/
  capytown_final/
    carrito/       # Python: navegación y control
    estacion/      # lógica de intercambio, brazo lógico
    web/           # reproducción virtual y monitor ROS
    pruebas/       # 19 archivos de pruebas
    evidencias/    # resultados anteriores
    diagnostico_granprix.txt
    requirements_entorno.txt
  GranPrix-main/GranPrix-main/
    docs/arquitectura/
    pc-race/       # juez oficial
  microrospi5pc/yahboomcar_ws/src/  # fuentes del simulador
  ROBOTICA-Reto_1/
  scripts_pdi/
```

## Resultados verificados del ZIP

Fuente: `capytown_final/evidencias/vision_medium_02/{resumen.json,pits_vision.csv,calibracion_vision.csv,trayectoria_guiada.csv}`. Se separan 16 filas `intercambio` de la fila `retorno`.

| Indicador | Resultado |
|---|---:|
| Estado | FIN |
| Vueltas / intercambios lógicos | 4 / 16 |
| Error medio antes / después | 11,50 / 1,57 cm |
| Error máximo después | 2,83 cm |
| Error angular máximo después | 2,86° |
| Pits con menor error | 15/16 (93,75 %) |
| Tiempo máximo registrado de pit lógico | 5,85 s |
| Máximo de reintentos | 1 |
| Retorno final E1, estimación visual | 0,85 cm |
| cd final / ca final | 0,9854347 / 1,0144217 |
| Muestras de calibración | 16 |
| Pruebas unitarias | 182/182 |

La carpeta `vision_low_08` también contiene una tanda FIN de 4 vueltas y 16 intercambios. Estos tiempos corresponden al intercambio lógico, no al movimiento físico del brazo. No hay tiempo total oficial certificado ni medición externa de la precisión en todos los docks. No confundir error de AprilTag con posición verdadera. Las mediciones no demuestran por sí solas convergencia a escalas físicas verdaderas.

## Módulos principales

| Archivo relativo a `capytown_final` | Función |
|---|---|
| `carrito/navegacion.py` | Docks nominales, geometría y plan de tramo |
| `carrito/calibracion.py` | Escalas cd, ca y actualización |
| `carrito/ejecutor.py` | Ejecución de movimientos |
| `carrito/vision_tag.py` | Detección/estimación de pose AprilTag |
| `carrito/reset_pose.py` | Corrección interna de pose |
| `carrito/acople.py` | Control de acople fino |
| `carrito/vuelta_ros.py` | Recorrido ROS anterior |
| `carrito/tags_virtuales.py` | Renderiza y detecta tags de cámara virtual |
| `carrito/tanda_vision.py` | Controlador V2.4 con IMU, recalibración y guiado |
| `carrito/comunicacion_mqtt.py` | Laboratorio MQTT independiente, no integrado al movimiento |
| `carrito/maquina_estados.py` | Demo de máquina de estados |
| `carrito/registro.py` | CSV de demo, algunos solo contienen cabeceras |
| `estacion/estrategia.py`, `brazo_simulado.py` | Roles y cambios lógicos, no cinemática JetCobot |
| `web/tablero.py`, `index.html` | Reproducción de demo en 8080 |
| `web/en_vivo.py`, `en_vivo.html` | Telemetría ROS de solo lectura en 8081 |

## Arquitectura y límites

El simulador es cinemático 2D y RViz visualiza el mundo. V2.4 publica `/cmd_vel` directamente, consume `/odom`, `/imu/data_raw`, `/sim/collision` y `/granprix/sim/tag_pose/e1` a `e4`. El renderizador de tags usa `/sim/pose` para fabricar una imagen virtual y publica `/granprix/sim/camera_tags/image_raw`; el detector obtiene poses de esa imagen. No usar `/sim/pose` como entrada del control. El guiado usa twist de odometría e IMU y el CLI lo declara exclusivo del simulador; debe revisarse con el profesor ante las restricciones de lazo abierto. El reset interno no sustituye aún la publicación formal de pose/TF.

Los docks de `navegacion.py` son nominales (.4,.4), (2.4,.4), (2.4,2.4), (.4,2.4). El mundo `arena_rc1` usado por el equipo tiene un desplazamiento de +0.6 m en el mapa; la salida del simulador es (1,1,-pi/2). No extrapolar esos valores al hardware sin `dock_frames.yaml` y calibración real.

## Documentación oficial en la copia del curso

- `docs/arquitectura/00-contrato-mqtt.md`: mensajes, QoS, ACL y unidades.
- `03-microros-pi5-carrito.md`: nodos, twist_mux, secuencia pit, grabador.
- `01-pc-race.md` y `pc-race/README.md`: juez oficial y configuración.
- `02-jetcobot-estacion.md`: arquitectura de estaciones, etapa posterior.
- `04-despliegue-ssh.md`: diseño del despliegue.

No se encontraron en esta copia `dock_frames.yaml`, `deploy.sh`, un guardián oficial implementado ni `station_sim` con esos nombres. Solicitar las versiones del curso antes de construir sustitutos definitivos. Repositorio de referencia: https://github.com/codeplai/GranPrix (la copia incluida es la base de estas guías, no se ha sustituido por la versión remota).


## Actualización de traspaso — 2026-12-02

Avance reproducido en Diego: 4 vueltas ROS virtuales, 16 cambios lógicos; 11.03 a 1.56 cm (85.82%), máximo 2.36 cm, 4.96 grados, pit máximo 6.35 s. 196 pruebas CapyTown acumuladas (no suite única), 126 Race Control. AprilTag medio 19.58 ms. Nueva reproducción IPC: 16/16 con cuatro procesos. No integra ROS con juez.
