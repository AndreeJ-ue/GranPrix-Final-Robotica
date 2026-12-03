# 05 — Plan de desarrollo V2.5: finalizar el carrito antes del JetCobot

**Estado:** diseño de trabajo pendiente, no código implementado. Mantener V2.4 como referencia estable. El propósito es poder reemplazar estaciones virtuales por JetCobot sin reescribir la navegación. La validación física es posterior.

## Fase 23 — Juez oficial

Ejecutar todos los pasos de 04. Entregar resultados de pytest, ledger, captura de juez, estado HTTP y mensajes MQTT de una tanda sintética. No confundirla con la prueba de navegación. Obtener del profesor la plantilla ROS oficial, `dock_frames.yaml`, guardián, validador, reglas de turno de estación y despliegue. El README de PC-Race dice que la asignación de turno de estación está pendiente; no falsificar turnos oficiales. Acordar un emisor local de prueba para estaciones si aún no está disponible, aislado del broker del concurso.

## Fase 24 — Integración MQTT de V2.4

### Archivos propuestos (no existen aún con estos nombres)

| Archivo | Trabajo |
|---|---|
| `carrito/puente_mqtt.py` | Cliente de red, traducción y registro de contrato |
| `carrito/tanda_integrada.py` | Orquestación ROS, control de fase y pit externo |
| `estacion/estacion_virtual.py` | Estaciones 1 a 4 independientes del controlador, con roles |
| `carrito/tanda_vision.py` | Conservar lógica estable; extraer una interfaz de intercambio no bloqueante si se requiere |
| `carrito/comunicacion_mqtt.py` | Reutilizar validación y laboratorio sin cambiar contrato |
| `pruebas/test_integracion.py` | Pruebas de mensajes, tiempos, duplicados, desconexiones |

Si se recibe plantilla oficial, adaptar a sus nodos y paquetes, no duplicarlos. Mantener la API de V2.4 y sus 182 pruebas.

### Contrato oficial v1

Fuente: `docs/arquitectura/00-contrato-mqtt.md` y `pc-race/contrato/{modelos,topicos}.py`. En los ejemplos eq01 es equipo de laboratorio, no asignación real.

| Tópico | Dirección desde carrito | QoS | Retenido |
|---|---|---:|---|
| `granprix/carrera/estado` | lee | 1 | sí |
| `granprix/carrera/bandera` | lee | 1 | no |
| `granprix/eq01/turno` | lee | 1 | sí |
| `granprix/estacion/1/turno` (1 a 4) | estación lee del juez | 1 | sí |
| `granprix/estacion/1/estado` (1 a 4) | lee | 1 | sí |
| `granprix/estacion/1/solicitud` (1 a 4) | publica | 1 | no |
| `granprix/estacion/1/resultado` (1 a 4) | lee | 1 | no |
| `granprix/eq01/telemetria` | publica | 0 | no |
| `granprix/eq01/evento` | publica | 1 | no |
| `granprix/eq01/vuelta` | publica | 1 | no |

Fase oficial: `pendiente`, `calentamiento`, `carrera`, `roja`, `fin`; bandera solo `verde` o `roja`. Estación: `LIBRE`, `ESPERANDO`, `CAMBIANDO`, `LISTA`, `OFFLINE`. El juez de esta copia marca autorización de carrito también en fase roja; nunca usar solo `autorizado` como permiso de movimiento.

Ejemplos ilustrativos (no publicar a carrera real; generar `ts` actual, no reutilizar el ejemplo):

```json
{"v":1,"ts":1764001234.12,"equipo":1,"dock":2,"pose":{"dx":0.021,"dy":-0.012,"dth":1.8},"pieza_trae":"A"}
```

```json
{"v":1,"ts":1764001240.02,"equipo":1,"ok":true,"pieza_dejo":"B","t_cambio":5.8}
```

```json
{"v":1,"ts":1764001300.5,"equipo":1,"tipo":"pit_ok","estacion":2,"declarada":true}
```

`dx`, `dy` en metros, `dth` en grados; reloj Unix sincronizado para mensajes y monotónico para intervalos locales. Pieza vacía se representa como null. Telemetría hasta 5 Hz. `VueltaMsg` requiere `equipo`, `numero`, `t_inicio`, `t_fin` y admite `estaciones`. Intervención requiere `subtipo` (`fisica`, `web`, `teleoperacion`, `software`). No inventar campos requeridos ni nuevas versiones. En QoS 1 puede haber duplicados: serializar una sola solicitud pendiente por equipo/dock, validar timestamp/tanda cuando exista, descartar resultados viejos o de otro equipo y hacer idempotentes cambios y cierre de vuelta. El contrato v1 no tiene ID de solicitud en `ResultadoMsg`: acordar correlación ampliada opcional con el profesor antes de introducir campos. Ante ambigüedad, detenerse y registrar error, no repetir un cambio físico a ciegas.

### Secuencia de una parada

1. Esperar conexión válida, fase carrera/permiso del juez y estación disponible, sin bandera roja. Mantener velocidad cero en espera.
2. Llegar y frenar; iniciar contador de pit desde freno. Acoplar ≤4 cm/6°, máximo 2 reintentos. Obtener pose medida válida.
3. Publicar solicitud por MQTT. Mantener cero en cada tick mientras espera respuesta; no bloquear callbacks ROS ni el watchdog.
4. Estación externa comprueba rol, turno, equipo, pose y pieza. Transiciones de estado, cambio simulado parametrizado y resultado válido.
5. Confirmar resultado `ok`, pieza y estación correspondiente (E1 null→A, E2 A→B, E3 B→C, E4 C→null). Ante rechazo o timeout registrar y permanecer en estado seguro.
6. Medir otra vez, reset interno, actualización cd/ca; registrar pit y salir solo si sigue permitido. Tiempo del pit incluye espera y cambio; no usar solo `t_cambio`.
7. Publicar vuelta al retornar E1, luego del tramo E4→E1, con estaciones reales completadas. No incrementar vuelta por conteo ficticio. Después de 4 vueltas cerrar sin cargar A otra vez.

## Fase 25 — Seguridad prioritaria antes de mover con MQTT

Archivos propuestos: `carrito/vigilante_red.py`, configuración `twist_mux`, pruebas `test_seguridad.py`. Según arquitectura del curso, el vigilante publica cero por `/cmd_vel_vigilante` con prioridad sobre navegación. V2.4 publica directo `/cmd_vel` y comprueba un único publicador; al migrar el mando a mux, actualizar esa verificación para que el **único publicador a ruedas sea el mux**, y navegación publique en su entrada propia (propuesta `/cmd_vel_control`). No dejar el controlador con una ruta de bypass.

- Estado seguro por defecto: sin mensajes frescos, sin autorización o sin sensor, cero. Bloqueo de arranque antes de suscripciones/estado vigentes. Bandera roja cancela permiso aun con turno autorizado. `fin` también detiene.
- Diseñar watchdog con temporizador monotónico, detección efectiva del broker (keepalive/latido activo/confirmación; no basarse únicamente en `on_disconnect` tardío ni en telemetría propia). Exigir parada ≤1,5 s incluso en pérdida silenciosa, no solo Ctrl+C del broker. `/granprix/enlace` a 2 Hz según arquitectura. Un enlace MQTT abierto no equivale a permiso de carrera.
- E-STOP enclavado, prioridad máxima, no rearranque automático por reconexión, limpieza explícita y permiso nuevo según reglas. Registrar reinicios e intervenciones honestamente. Mantener límites de velocidad y validación de NaN, antigüedad de sensores y colisión. Si el vigilante muere, mux/hardware debe detener por timeout; comprobar con pruebas.
- Probar en simulación: bandera roja, fin, turno falso, mensajes desactualizados, respuesta equivocada, estación offline, timeout, pérdida del broker, pérdida silenciosa de red, reinicio, E-STOP y sensor ausente. Medir tiempo desde evento de fallo hasta mando cero y hasta detención según odometría; documentar ambos. No probar desconexión con robot físico en movimiento.
- En T3, observar comandos (cuando ya existe el mux): `ros2 topic info /cmd_vel`, `ros2 topic echo /cmd_vel`, `ros2 topic hz /granprix/enlace`. En T2/T3, para una carrera de laboratorio ya integrada y con área simulada, `curl -fsS -X POST http://localhost:8082/api/bandera/roja`; comprobar cero y que no se reanuda sin condiciones válidas. Para verde `curl -fsS -X POST http://localhost:8082/api/bandera/verde`; solo cuando corresponda. T4 Ctrl+C para prueba controlada de pérdida de broker. Estos pasos dependen del código nuevo y no certifican la V2.4.

## Fase 26 — Tablero real

Extender `web/en_vivo.py` o implementar tablero de plantilla oficial; conservar 8081 y evitar duplicar juez 8082. Mostrar posición, cámara, velocidades, escalas cd/ca, errores, piezas, pits, vueltas, reloj, estados MQTT, bandera, enlace e intervenciones. Los controles de iniciar, reiniciar, E-STOP e intervención deben llamar interfaces del controlador; no publicar movimientos directamente ni dar órdenes reservadas al juez. Registrar acciones y proteger acceso si se expone fuera de localhost. Demo 8080 no puede hacerse pasar por datos en vivo.

## Fase 27 — Evidencias integradas

Crear grabador y ampliar `registro.py`. Un directorio nuevo por tanda, origen/versión/configuración identificables; cinco CSV `sensores.csv`, `vueltas.csv`, `pits.csv`, `intervenciones.csv`, `mensajes.csv`; calibración, trayectoria y `resumen.json`. Usar cabeceras oficiales cuando llegue el validador, las actuales son provisionales. Registrar marcas de tiempo de freno, solicitud, respuesta, nueva medición y salida. Videos MP4 por vuelta, 640x480 a 15 fps según requerimiento trabajado, sin rellenar escenas inexistentes. ROS bag con odom, IMU, tag, escala, mandos y enlace. No capturar passwords ni secretos. Registrar tiempo total real de tanda; sin NTP certificado, indicar limitación. Los registros de demo existentes no sustituyen los de integración.

Comando de **diagnóstico manual existente** para T9 (con T1/T7 activos y antes de la tanda):

```bash
cd ~/robotica/capytown_final
source /opt/ros/humble/setup.bash
export ROS_DOMAIN_ID=0 ROS_LOCALHOST_ONLY=1
ros2 bag record -o "evidencias/bag_repro_$(date +%Y%m%d_%H%M%S)" /odom /imu/data_raw /cmd_vel /granprix/sim/tag_pose/e1 /granprix/sim/tag_pose/e2 /granprix/sim/tag_pose/e3 /granprix/sim/tag_pose/e4
```

Cerrar con Ctrl+C al terminar y ejecutar `ros2 bag info RUTA_REAL_DEL_BAG` sustituyendo la ruta. Es una grabación manual de prueba, no el grabador por vuelta ni evidencia de escala y enlace aún inexistentes. Cámara y otros tópicos pueden agregarse después de verificar almacenamiento y QoS.

## Fase 28 — Arranque integral (propuesta futura)

Crear launch ROS 2, posiblemente `granprix_carrito/launch/carrito.launch.py` según plantilla y estructura del curso. Empaquetarlo correctamente con `package.xml` y recursos, no basta un archivo suelto. Separar broker y juez del launch local. Diseñar parámetros `equipo`, broker, simulación, número de vueltas, carpeta de salida. Nunca simular intercambios dentro del carrito cuando se está probando MQTT.

| Orden | Terminal | Proceso |
|---:|---|---|
| 1 | T4 | Broker Mosquitto — comando de 04 existente |
| 2 | T8 | Race Control — comando de 04 existente |
| 3 | T1 | Simulador Yahboom — comando de 03 existente |
| 4 | T7 | AprilTags — comando de 03 existente |
| 5 | T10 | Estaciones virtuales externas — pendiente |
| 6 | T6 | Dashboard integrado — pendiente (monitor actual existe) |
| 7 | T9 | Grabador — pendiente (bag manual existe) |
| 8 | T2 | Controlador integrado + vigilante/mux — pendiente |
| 9 | T3 | Diagnóstico ROS/MQTT y consultas |

**9 terminales propuestas** (T1,T2,T3,T4,T6,T7,T8,T9,T10); el launch final podrá agrupar procesos y reducirlas. T5 se excluye porque es demo. No ejecutar el simulador `simulador_carritos.py` al mismo tiempo que el controlador del equipo: generaría mensajes ficticios para el juez.

Objetivo futuro (NO disponible en el ZIP; definir CLI e implementar primero): `python3 -m estacion.estacion_virtual` para T10, `python3 -m carrito.tanda_integrada` o el launch del paquete para T2. No fijar argumentos inventados como si existieran. Una vez implementados, agregar sus comandos reales al documento 03 y verificar `--help`.

## Criterios para cerrar el carrito en simulación

- Regresión: 182 pruebas anteriores + nuevas de contrato, integración y seguridad; sin fallos.
- Tanda de 4 vueltas con ruido medio, 16 intercambios externos correctos y registro aceptado por el juez. Verificar 4 vueltas válidas, no solo 4 reportadas.
- Tiempo total ≤12 min; pits ≤10 s según definición freno/salida; errores ≤4 cm y ≤6°, máximo 2 reintentos; reducción de error en ≥70% según rúbrica trabajada y análisis de escalas. No asegurar convergencia solo por medir cd/ca.
- Ninguna intervención humana durante una tanda nominal; las pruebas de fallo se registran aparte. Sin mensajes obsoletos, duplicación de carga ni bypass del mando seguro.
- Pruebas repetidas con ruido (propuesta: al menos tres tandas integradas, guardar las fallidas también), tablero y evidencias completas, código reproducible en la PC del compañero.
- Documentar contrato de estación para integrar JetCobot; no confundir estación virtual con cinemática real. Aún quedan validaciones físicas y aprobación del profesor del guiado y dock frames.


## Actualización de traspaso — 2026-12-02

Estado actualizado: 23 validación independiente; 24 reproducción lógica IPC y variante MQTT pendiente de ejecución; 25 seguridad lógica probada previamente, faltan guardián/mux y pérdida silenciosa; 26 dashboard informativo operativo; 27 CSV parciales, bag preliminar; 28 lanzador lógico disponible, launch ROS pendiente. La navegación conjunta y aceptación del juez no están demostradas.
