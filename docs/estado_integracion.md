# Estado conjunto: avance V2.5 del compañero + nuestro paquete

Revisión del 2 de diciembre de 2026. Fuentes:
- `ExFinal/GranPrix_CapyTown_V25_LABORATORIO (1)/robotica/capytown_final`: código, `ESTADO_V25.md`, `ENTREGA_V25.md`, `guias_v25/`.
- El checklist de 9 fases (`FASE 1 — Integración ROS 2 y MQTT.md`).
- Este repo (`capytown_eq05_final`).

## En tres líneas

- **V2.5 (compañero):** el carrito da 4 vueltas con 16 intercambios en el **simulador Yahboom con RViz**, con tags virtuales. Race Control y el broker se probaron solos. El MQTT de V2.5 es una **reproducción de un CSV histórico** en un tópico aislado de laboratorio. Ellos mismos lo dicen: "exclusivamente simulación, sin hardware, no integra ROS con juez".
- **Nosotros:** un paquete ROS 2 alineado al contrato oficial. La visión **ya detecta los 4 tags con la cámara real del carrito**. El piloto está simulado (80/80 vueltas válidas) y tenemos un banco que simula Race Control y las estaciones dentro del carrito. Todavía no tenemos puente MQTT ni dimos una vuelta en el carrito real.
- **Nadie tiene aún:** una tanda con navegación, MQTT, estaciones y juez **a la vez**, ni una vuelta en el carrito real.

## Qué tiene cada uno

| Componente | V2.5 (compañero) | Nosotros | Comentario |
|---|---|---|---|
| Simulador con RViz | ✅ `yahboomcar_sim` (arena_rc1) | ❌ (solo el `mundo.py` en Python) | El suyo sirve de banco visual |
| Navegación | ✅ `tanda_vision.py` en el simulador. Usa la IMU y, con `--guiado`, **corrección transversal con `linear.y`** en las rectas | ✅ `logica_piloto.py`: lazo abierto con escalas hasta 15 cm antes y acople guiado por el tag. Diferencial (`v`, `w`) | Ver riesgos 1 y 2 |
| Visión | Tags **virtuales** renderizados desde `/sim/pose`. `vision_tag.py` lee imágenes sueltas | ✅ **Cámara real**: V4L2 MJPG 1280×720, detección en dos pasadas (bug de OpenCV 4.8), ajuste planar de 3 grados de libertad. Comprobado en el carrito: 4 tags en 10/10 fotos | Falta calibrar la nuestra con el tablero de ajedrez y la cruz |
| Acople y recalibración cd/ca | ✅ En el simulador: 11,0 → 1,56 cm, máx. 2,36 cm / 4,96° | ✅ En simulación: 1,7 → 0,8 cm, máx. 1,6 cm. cd/ca convergen a la escala real | Enfoques parecidos; resultados comparables |
| Contrato MQTT | ✅ Validación de mensajes y estados (`comunicacion_mqtt.py`, `puente_mqtt.py`) | ✅ `core/contrato.py`: tópicos, constructores, `dth` en grados, filtro de resultados de otro equipo | Ambos coinciden con el contrato v1. **Su copia del repo del profe es idéntica a la nuestra** |
| Puente MQTT ↔ ROS en vivo | ❌ Solo laboratorio aislado y reproducción de CSV | 🟡 `puente_web.py` + `core/puente.py`: contrato completo, sonda QoS 1 para el enlace, tablero HTTP con E-STOP e intervenciones. Probado contra los modelos de Race Control, **todavía no con un broker real** | Probarlo con el broker de Diego |
| Race Control | ✅ Instalado y probado con broker local (126 pruebas, simulador de carritos) | ❌ No lo corrimos | Ellos ya saben levantarlo: reutilizar su guía 04 |
| Estaciones virtuales | ✅ 4 procesos separados, con roles A/B/C y protección contra duplicados | ✅ `banco.py` (dentro del carrito) + `app_equipo` (`cambiar(pose, pieza_trae)`) | Las suyas hablan en un namespace de laboratorio, no en `granprix/estacion/N/...` |
| Seguridad | 🟡 Monitor informativo de 1,5 s, sin parar motores. Twist_mux pendiente | ✅ `vigilante` (`core/vigilancia.py`): para sin broker en ≤1,5 s, E-STOP enclavado, roja, piloto colgado, recorte 0,2/0,8. El piloto se pausa con él | Probar en el carrito. Twist_mux solo si llega la plantilla del curso |
| Tablero | ✅ Informativo dinámico (8084) + telemetría ROS (8081) | ❌ Esqueleto | Usar el suyo y conectarlo a los datos en vivo |
| Evidencias | 🟡 CSV de demo, bag preliminar, sin MP4 | 🟡 `/carrito/pit` (fila de pits.csv), `/pit/medicion`, `/pit/calibracion`. `registro.py` esqueleto | Falta grabador por tanda en los dos |
| Pruebas | 196 propias + 126 de Race Control | 54 carrito + 16 estación | |
| Carrito real | ❌ Nunca | 🟡 Cámara y detección verificadas. El paquete compila en `ros2_dev`. El piloto aún no está copiado | |

## El checklist de 9 fases, con lo que hay

Leyenda: ✅ hecho · 🟡 parcial · ❌ falta. **Sim** = probado en simulación, **Real** = probado en el carrito.

### Fase 1 — Integración ROS 2 y MQTT
| Ítem | Estado | Dónde | Qué falta |
|---|---|---|---|
| Navegación estable | ✅ Sim (los dos) | `tanda_vision.py` / `logica_piloto.py` | Elegir una base (ver propuesta). Probarla en el Real |
| Puente MQTT con el controlador | 🟡 | `puente_web.py` | Probar con el broker y Race Control de Diego |
| Sustituir BrazoSimulado por MQTT | ✅ en nuestro piloto | `logica_piloto.py` ya manda `solicitud` y espera `resultado` | Nada en la lógica, solo el puente |
| Enviar pose al llegar | ✅ Sim | `contrato.solicitud` (dx, dy en m, dth en grados) | — |
| Esperar confirmación | ✅ Sim | Estados ESPERANDO/INTERCAMBIO del piloto | — |
| Validar respuestas y evitar duplicados | 🟡 | Filtro de equipo en nuestro contrato; protección contra duplicados en el suyo | Unir los dos y añadir prueba de QoS 1 duplicado |
| Desconexiones, rechazos, timeouts | 🟡 | Límites de la FSM (INTERCAMBIO 12 s), reintento ante rechazo | Enlace caído → parar (Fase 3) |
| 16 intercambios externos en 4 vueltas | 🟡 Sim con `banco` | — | Con broker + estaciones externas reales |

### Fase 2 — Race Control
| Ítem | Estado | Qué falta |
|---|---|---|
| Conectar con el juez oficial | 🟡 Ellos lo levantaron solo | Conectar nuestro puente a su broker local |
| ID del equipo | 🟡 | Ellos usan eq01 (laboratorio), nosotros 5. Unificar con un parámetro |
| Turno, estado y banderas | ✅ en la lógica | Llegan por el puente (pendiente) |
| Telemetría, eventos, vueltas | 🟡 | Los mensajes existen; falta publicarlos por MQTT. Telemetría a ≤5 Hz |
| Intervenciones | ❌ | Botón en el tablero + `subtipo` |
| 4 vueltas aceptadas por Race Control | ✅ Sim con la regla replicada (`banco`, `mundo.py`) | Con el juez real |

### Fase 3 — Seguridad (**hacer antes de mover el carrito con MQTT**)
| Ítem | Estado | Qué falta |
|---|---|---|
| Vigilante efectivo | ✅ código + pruebas | Probar en el carrito |
| twist_mux | ❌ | Configurar: E-STOP > vigilante > teleop > piloto. Un solo publicador a `/cmd_vel` |
| Bandera roja / sin autorización / durante el intercambio | ✅ en la lógica del piloto (v = 0) | Probarlo con el vigilante |
| Pérdida del broker ≤1,5 s | ✅ código + pruebas | El puente manda una sonda QoS 1 y el enlace exige PUBACK de hace menos de 1,0 s. Medido en la laptop (10 dic): frena en ~1,1 s con el broker congelado. Falta en el carrito |
| E-STOP enclavado sin rearranque automático | ✅ código + pruebas | Probar en el carrito |
| Límites 0,2 m/s y 0,8 rad/s | ✅ (usamos 0,10 y 0,5) | Recortarlos también en el mux |
| Pruebas en RViz | ❌ | Con su simulador |

### Fase 4 — Estaciones externas simuladas
| Ítem | Estado | Qué falta |
|---|---|---|
| Contrato MQTT oficial | 🟡 | Las suyas usan `laboratorio/v25/...`; `banco` usa ROS. Hacer una versión en `granprix/estacion/N/...` |
| E1–E4 con A/B/C | ✅ (los dos) | — |
| Estados LIBRE/ESPERANDO/CAMBIANDO/LISTA/OFFLINE | ✅ suyo | — |
| Tolerancia 4 cm / 6° y secuencia de piezas | ✅ (los dos) | — |
| Interfaz para el JetCobot | ✅ nuestro `app_equipo` (`cambiar(pose, pieza_trae)`) | Llega la plantilla oficial con `BrazoJetCobot` |

### Fase 5 — Tablero
🟡 El suyo existe (8081 telemetría, 8084 central). Falta alimentarlo con `/carrito/estado` (que ya publicamos a 2 Hz), `/camara/image/compressed`, escalas, pits y estaciones. También faltan los botones de iniciar, reset y E-STOP, que deben ir al piloto (`/granprix/orden`) y no a `/cmd_vel`.

### Fase 6 — Evidencias
🟡 Ya publicamos el material crudo (`/carrito/pit`, `/pit/medicion`, `/pit/calibracion`, `/carrito/vuelta`). Falta `registro.py`, que debe escribir lo siguiente en una carpeta por tanda:
- sensores, vueltas, pits, intervenciones y mensajes (CSV);
- resumen.json;
- MP4 de 640×480 a 15 fps por vuelta, desde `/camara/image/compressed`;
- un rosbag2.

### Fase 7 — Lanzador
🟡 Tenemos `carrera.launch.py` y `banco.launch.py`. Falta la configuración de twist_mux y el lanzamiento conjunto con el puente y el registro. Race Control y el broker van aparte, como ya lo hacen ellos.

### Fase 8 — Validación
| Ítem | Estado |
|---|---|
| Pruebas anteriores | ✅ 196 suyas / 70 nuestras, en suites separadas |
| 1 y 4 vueltas sin ruido / ruido bajo / medio | ✅ Sim (los dos, por separado) |
| Aceptación de Race Control | ❌ con el juez real |
| Desconexiones y banderas rojas | 🟡 Lógica probada; falta con broker |
| **Todo en el carrito real** | ❌ |

### Fase 9 — Documentación
🟡 Hay mucha documentación, pero repartida en dos repos. Faltan el informe de 2 páginas, la predicción final y un solo README.

## Riesgos al llevarlo al carrito real

1. **`linear.y`: resuelto, NO sirve.** El carrito real es **diferencial**: tiene 4 motorreductores y llantas de goma, sin rodillos mecanum (foto del 2 de diciembre). El `--guiado` de V2.5 corrige el desvío mandando velocidad de costado (`linear.y`). En el carrito real ese comando se ignora, así que esa corrección no existe fuera del simulador. Nuestro piloto solo usa `v` y `w`.
2. **Lazo cerrado: el profe lo permite**, siempre que documentemos qué cambiamos y cómo, en el código y en los parámetros. Entonces podemos sostener el rumbo con la IMU en las rectas, corrigiendo con `w`, no con `linear.y`. Va al informe como cambio respecto al lazo abierto del reto.
3. **Docks del simulador.** `arena_rc1` está corrida +0,6 m y el carrito arranca en (1, 1, −π/2). Al pasar al piso real se usan los docks del reto: (0,40, 0,40) … (0,40, 2,40).
4. **Tags virtuales.** Los suyos salen de `/sim/pose` sin distorsión ni montaje real. Los resultados de acople del simulador no garantizan la precisión con la cámara real. Por eso primero hay que calibrar la nuestra.
5. **Dos bases de código.** Si seguimos las dos en paralelo, el puente, la seguridad y el registro se escriben dos veces.

6. **El brazo con cámara (código de Sergio) choca con la arquitectura del curso.** El doc 02 del profe dice dos cosas: "el brazo no usa cámara y la pose del carrito la mide el carrito" (decisión D3), y que `app_equipo` solo puede usar el objeto `brazo` que recibe (mover, abrir y cerrar el gripper, soltar torque). Además, Race Control despliega nuestra app por SSH y el supervisor del curso es el dueño del brazo. El script de Sergio abre la cámara y `pymycobot` directamente y se dispara por detección de movimiento, así que **no puede correr tal cual en la carrera**. Lo que sí sirve, y mucho:
   - su calibración y las coordenadas reales del brazo: dónde queda la cuna del carrito parado en la cruz, el almacén y la bandeja;
   - su secuencia de agarre (aproximar 60 mm arriba, bajar, cerrar, subir).

   Todo eso va a nuestra `EstrategiaCambio`, que corrige la posición de la cuna con el `dx`, `dy`, `dth` que manda el carrito.

## Decisiones (2 de diciembre)

| Tema | Decisión | Quién decidió |
|---|---|---|
| Base del código del carrito | Nuestro paquete `capytown_carrito` (ver abajo qué se toma de V2.5 y qué se cambia) | Equipo |
| Corrección en las rectas | Permitida si se documenta → retención de rumbo con IMU por `w` | Profe |
| `ROS_DOMAIN_ID` | Se queda en 20 | Profe |
| Carrera | **Lunes 7 de diciembre.** Sin laboratorio el sábado 5 ni el domingo 6 | Profe |
| Circuito | Uno ya armado para toda la sección, con las cruces marcadas | Profe |
| Tracción | Diferencial; `linear.y` descartado | Foto del carrito |

### Qué cambia respecto a V2.5 (para el informe y para el grupo)

| De V2.5 | Qué pasa | Por qué |
|---|---|---|
| `tanda_vision.py` (navegación) | Se reemplaza por `logica_piloto.py` | Corre igual en el simulador y en el carrito. Usa la cámara real en vez de `/sim/pose` y no depende de `linear.y` |
| Retención de rumbo con IMU | **Se porta** a nuestro piloto | Es lo mejor de V2.5 y el profe lo permite |
| Corrección lateral (`--guiado`, `linear.y`) | Se descarta | El carrito es diferencial |
| Recalibración cd/ca | Se queda la nuestra | Son equivalentes; la nuestra ya está integrada con el acople |
| `vision_tag.py` + `tags_virtuales.py` | Solo para el simulador, mediante un adaptador a `/tag/pose` | En el carrito manda nuestra visión real |
| Estaciones virtuales | **Se reutilizan**, cambiando el namespace de `laboratorio/v25/...` a `granprix/estacion/N/...` | Ya tienen roles, estados y protección contra duplicados |
| Race Control + broker (guías 03 y 04) | **Se reutilizan tal cual** | Ya los saben levantar |
| Tablero 8081/8084 | **Se reutiliza**, alimentado con `/carrito/estado` y la cámara | |
| Pruebas | Se mantienen las suyas de los módulos que seguimos usando + las nuestras | Las de `tanda_vision` dejan de aplicar al carrito |

### Material de visión (Ernesto)
- **Tags:** si el circuito ya trae los tags montados, no hace falta imprimir. Hay que medir dónde quedan respecto a cada cruz (distancia y altura) y anotar sus IDs. Si no los trae, imprimir IDs 1–4 de 6 cm al 100 % (`herramienta_apriltag.py crear --id N --tamano-mm 60`).
- **"Tablero de ajedrez":** es una **hoja A4 impresa** con un patrón de cuadros, pegada a un cartón. No es un tablero de verdad. Mejora la precisión pero **no es obligatoria**: sin ella usamos el FOV nominal más la calibración conjunta en la cruz (`calibrar_vision tag` / `cabeceo`), que absorbe la mayor parte del error a 15–45 cm con el tag cerca del centro de la imagen.

## Reparto propuesto

Los dos compañeros con WSL pueden trabajar en paralelo sin pisarse, porque cada uno toca archivos distintos. Todo lo nuevo va dentro de este repo.

| Quién | Qué | Dónde se prueba | Listo cuando |
|---|---|---|---|
| **Claude + Andreé** | ✅ Puente MQTT con sonda de enlace (ya estaba). ✅ Vigilante con E-STOP enclavado y pausa del piloto. ✅ Retención de rumbo con IMU. ✅ `adaptador_sim` + `simulador.launch.py`. Pendiente: probarlos en el carrito el jueves | Pruebas sin ROS (87 ✅) + `banco` en el carrito | El piloto habla con el broker y para solo al cortar la red |
| **Diego (WSL)** | Race Control + broker en su PC. Estaciones virtuales con los tópicos oficiales `granprix/estacion/N/...` (equipo 5). Después, una tanda de su simulador con nuestro piloto + puente | Su WSL | Race Control marca vueltas válidas de nuestro carrito simulado |
| **Compañero 2 (WSL)** | `registro.py`: una carpeta por tanda con los 5 CSV, resumen.json, MP4 640×480 a 15 fps por vuelta desde `/camara/image/compressed`, rosbag2. Conectar su tablero a `/carrito/estado` | Con un bag grabado del carrito o del simulador | Una tanda deja la carpeta completa |
| **Ernesto** | Tags y patrón A4. Medir en el circuito la posición del tag respecto a cada cruz | Laboratorio | Fotos/medidas anotadas |
| **Sergio** | Pasar su agarre a nuestra `EstrategiaCambio` (`estacion/app_equipo`): coordenadas reales de la cuna, del almacén y de la bandeja, y tiempos por toma | Brazo del laboratorio | `cambiar()` hace E1, E2, E3 y E4 con el brazo simulado y luego con el real |

## Plan hasta el lunes 7

| Día | Laboratorio | Qué se hace |
|---|---|---|
| **Mié 2** (hoy) | — | Puente MQTT, vigilante, IMU. Diego levanta Race Control y prueba el puente desde su WSL. Ernesto imprime |
| **Jue 3** | ✅ | Calibrar la visión en el circuito. Primer tramo real E1→E2 con `banco`. Medir cd/ca. Sergio mide las coordenadas del brazo |
| **Vie 4** | ✅ | 4 vueltas con `banco`. Luego con broker + Race Control y las estaciones del curso, si están disponibles. Grabar todo (bag + MP4). **Último día con el carrito** |
| **Sáb 5 / Dom 6** | ❌ | Analizar los bags, ajustar parámetros en simulación, informe de 2 páginas, predicción firmada, README |
| **Lun 7** | Carrera | Calentamiento: una vuelta de calibración y luego la tanda |

Riesgo principal: **solo hay dos días con el carrito.** Lo que no esté probado en el carrito el viernes llega a la carrera sin probar. Por eso el jueves va primero lo físico (visión y tramo) y lo de software se prueba en paralelo en WSL.
