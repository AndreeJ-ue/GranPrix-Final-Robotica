# Plan del reto final · GranPrix Delivery Semiautónomo · eq05

> Supuesto: somos el **equipo 05** (Grupo 5 de RC-1). Si el docente asigna otro número, cambian
> `equipo` en `carrito/capytown_carrito/config/carrito.yaml`, la IP (192.168.50.100 + NN) y el nombre del repo.

**Objetivo de diseño:** cero intervenciones. Con eso se gana, en la rúbrica vale 3 puntos de
Autonomía, y además protege los 4 puntos de Tanda y los 3 de Pit. Cada decisión de abajo busca
que el carrito **salga solo de cualquier problema** antes de llegar a FALLA.

**Fuente:** reto (artifact del curso) + repo del curso `GranPrix` (github.com/codeplai/GranPrix,
copia local en `Reto Carro/ExFinal/GranPrix`, commit 285c829). Donde los dos no coinciden, se
anota en la sección 8.

---

## 1. Qué programa cada uno

El repo del curso cambió el reparto respecto al texto del reto:

| Parte | Curso | Equipo (nosotros) |
|---|---|---|
| Race Control | todo (`pc-race/`, ya hecho) | — |
| Estación | `supervisor_estacion`: MQTT, turno, valida la pose (≤ 4 cm, ≤ 6°), bandera roja, tiempo máximo, congela el brazo; puerto `BrazoJetCobot`; despliegue por SSH | **solo** la estrategia de cambio: `cambiar(pose, pieza_trae) -> ResultadoCambio` |
| Carrito | plantilla ROS 2: `puente_mqtt`, `vigilante_red` (twist_mux), `tablero_web` (lo extendemos), `grabador`, `granprix_msgs` | `control_odometria`, `camara_apriltag`, `maquina_pit` |

Consecuencias:

- **El brazo ya no pasa por nosotros.** No hablamos con el broker ni con el JetCobot: el supervisor
  llama a nuestra estrategia con un objeto `brazo`. Race Control copia nuestro código a la estación
  por SSH (`/opt/granprix/...`) y reinicia el servicio. Ya no hay `deploy.sh` ni `git pull` en las Jetson.
- **El carrito trae piezas del curso.** Nuestros `vigilante`, `puente_web` y `registro` quedan
  como provisionales para desarrollar hasta que llegue la plantilla; ya usan sus nombres de tópico.
- **Ninguna de las dos plantillas está en el repo todavía** (`estacion/` solo tiene la herramienta
  de AprilTag; el carrito no tiene código).

## 2. Arquitectura del carrito

```
 cámara ──► vision_tag ──/tag/pose──┐                           (= camara_apriltag del curso)
                                     ▼
 /odom ─────────────────────────► piloto ──/cmd_vel_auto──► vigilante ──/cmd_vel──► motores
                          (= control_odometria + maquina_pit)     ▲  (provisional; luego twist_mux
                           FSM, tramo, acople, calibración,       │   con vigilante_red del curso)
                           reset map→odom, /pit/medicion          │ /granprix/enlace, /granprix/bandera,
                                     │  ▲                         │ /granprix/orden
                 solicitud, evento,  ▼  │ resultado, estado,      │
                 vuelta, telemetría     │ turno, orden            │
                                  puente_web ─────────────────────┘   (provisional; luego puente_mqtt
                                  ROS ↔ MQTT, tablero :8080            y tablero_web del curso)
                                     │ MQTT, usuario carrito05
                       broker Race Control 192.168.50.10:1883
```

| Nodo nuestro | Pieza del curso | Tópicos ROS | Estado |
|---|---|---|---|
| `vision_tag` | `camara_apriltag` (equipo, base del curso) | publica `/tag/pose`, `/tag/estado` | implementado y probado con imágenes sintéticas; falta el carrito real |
| `piloto` | `control_odometria` + `maquina_pit` (equipo) | `/odom`, `/tag/pose`, `/granprix/*`, `/estacion/*` → `/cmd_vel_auto`, `/tf`, `/pit/*`, `/estacion/solicitud`, `/carrito/*` | implementado; 20/20 tandas simuladas con 80/80 vueltas válidas; falta el carrito real |
| `vigilante` | `vigilante_red` + `twist_mux` (curso) | `/granprix/enlace` (Bool, 10 Hz; `False` frena al instante), `/granprix/bandera` | implementado, provisional |
| `puente_web` | `puente_mqtt` + `tablero_web` (curso) | `/granprix/*` ↔ MQTT, HTTP :8080 | implementado; vuelta válida contra el Race Control del curso en la laptop; frena ~1,1 s tras cortar el broker; falta el carrito real |
| `registro` | `grabador` (curso) | todo → disco | esqueleto, provisional |
| `banco` | (pruebas) | simula Race Control y las 4 estaciones dentro del carrito | implementado, para las fases 2 y 3 |

`core/contrato.py` arma y lee los mensajes del contrato sin pydantic (el Pi5 tiene Python 3.10 y el
contrato del curso pide 3.11+). `test_contrato.py` valida cada mensaje contra los modelos del curso.

## 3. Contrato y reglas de Race Control que nos afectan

| Regla (código del curso) | Qué hacemos |
|---|---|
| Todo mensaje lleva `v: 1` y `ts` (Unix, NTP). `dth` va en **grados** | El piloto trabaja en radianes; `contrato.solicitud` convierte |
| La solicitud lleva `pieza_trae`: nada en E1, A en E2, B en E3, C en E4 | `contrato.PIEZA_TRAE` |
| **Vuelta válida** = pits con resultado ok en E1, E2, E3, E4, en ese orden, entre `t_inicio` y `t_fin` (±1 s de reloj) | `t_inicio` justo antes de la solicitud en E1; `t_fin` al recibir el ok de E4. El regreso E4→E1 queda fuera de la vuelta |
| Pits y vueltas solo cuentan en fase `carrera` (o `roja`) | No arrancar en calentamiento; esperar fase `carrera` y `eq05/turno` con `autorizado` |
| Sin publicar 3 s → Race Control nos marca OFFLINE | Telemetría a 5 Hz siempre, también parado |
| La estación **rechaza** (resultado `ok: false`) si la pose sale de 4 cm o 6°; rechazar no es intervención | Volver a ACOPLANDO, máx. 2 reintentos, publicar evento `reintento` |
| Intervención = evento `tipo: intervencion` con `subtipo` (fisica, web, teleoperacion, software). No declarada y vista por el juez: 1 + 3 | Todo botón del tablero salvo Iniciar publica una; botón para **declarar** toques físicos |
| Desempate final: menor error medio `hypot(dx, dy)` de las solicitudes | Acoplar fino también paga en el ranking |
| Bandera solo `verde` o `roja`; fases `pendiente, calentamiento, carrera, roja, fin` | El tablero local puede mostrar más, pero el contrato es este |

## 4. Marcos y geometría

- `map`: origen en la esquina de la zona de 2,8 × 2,8 m, x hacia E2, y hacia E4, metros. Docks:
  D1 (0,40; 0,40), D2 (2,40; 0,40), D3 (2,40; 2,40), D4 (0,40; 2,40).
- Rumbo al llegar: D1 −90°, D2 0°, D3 90°, D4 180°. Cada tramo es girar +90° y avanzar 2,0 m.
- Tiempo nominal (0,10 m/s, 0,5 rad/s, intercambio de 6 s): tramo ≈ 6 + 3,1 + 20 = 29 s, vuelta ≈ 117 s,
  4 vueltas ≈ 7,8 min. Entra en los 12 min con unos 4 min de margen. Con intercambios más lentos (sección 6) se come el margen.
- `odom → base_link` lo da `odom_corrector` (calibrado en RC-0).
- `map → odom` lo publica el piloto y se corrige en cada pit con la pose medida (REP-105).
- Tag → dock: el repo del curso **ya no trae** `dock_frames.yaml`. La pose del tag respecto a la cruz
  del dock se mide en la zona y va en `carrito.yaml` (`T_dock_tag`).

## 5. Máquina de estados del piloto

```
ESPERA ─turno+carrera─► NAVEGANDO ─llegó─► ACOPLANDO ─en tolerancia─► ESPERANDO ─CAMBIANDO─► INTERCAMBIO ─resultado ok─► SALIENDO ─► NAVEGANDO
                            │                  │  fuera ×2                 │ ok:false → ACOPLANDO     │ ok:false / timeout
                            ▼                  ▼                           ▼ sin respuesta            ▼
                          FALLA ◄──────────────┴───────────────────────────┴──────────────────────────┘
```

| Estado | Qué hace | Límite | Al vencer |
|---|---|---|---|
| NAVEGANDO | Gira φ/ca y avanza L/cd | 1,5 × tiempo previsto | frena, mide; si no ve tag, FALLA |
| ACOPLANDO | Mide con el tag; si error > 4 cm o 6°, retrocede y entra con control polar | 3,5 s, hasta 2 reintentos | FALLA |
| ESPERANDO | Publica la solicitud; espera estado `CAMBIANDO` | 1,5 s, reenvía 1 vez | FALLA |
| INTERCAMBIO | Quieto; recalibra y resetea pose en paralelo | t máx. del supervisor + 1 s | FALLA |
| SALIENDO | Actualiza pieza y vuelta; publica `vuelta` tras E4 | inmediato | — |

**Lo que mostraron las pruebas de `core/acople.py`:** el carrito no se mueve de lado, así que
corregir 4–5 cm **laterales** exige retroceder ~14 cm y volver a entrar: **hasta 3,3 s** a
0,12 m/s en un uniciclo ideal. El error lateral nace del rumbo: 2° de error en 2,0 m ya son 7 cm.
Llegar bien es más barato que corregir: sostener el rumbo en la recta (IMU u odometría visual,
que además da +1 punto) vale más que afinar el acople.

## 5b. Visión del tag

Detalle y guía de laboratorio en `docs/fase1_vision.md`. Con imágenes sintéticas:

| | Error lateral medio (p95) | Error de giro medio (p95) |
|---|---|---|
| 640×480, solvePnP solo | 1,23 cm (2,96) | 1,83° (4,29) |
| 640×480, ajuste en el piso | 0,71 cm (1,71) | 1,04° (2,48) |
| 1280×720, ajuste en el piso | 0,13 cm (0,35) | 0,19° (0,49) |

Un tag de 6 cm a 28 cm dice poco del giro, y el giro mal medido se vuelve error lateral por el
brazo de ~38 cm hasta el centro del carrito. Por eso: ajuste con 3 incógnitas (el carrito va por
el piso), 1280×720 si la cámara lo da, y calibración del cabeceo y del tag de cada dock con fotos
en poses conocidas. Con el cabeceo 3° mal, el error llega a ~3 cm y ~4°, pero esas lecturas no
calzan (~4 px de reproyección) y se descartan.

## 5c. Piloto

Detalle, resultados y comandos en `docs/fase2_piloto.md`. Cambio importante respecto al diseño
inicial: el lazo abierto termina **15 cm antes** de la cruz y la entrada final la guía el tag sin
frenar. Frenar en la cruz y corregir después obligaba a retroceder y agotaba los reintentos.
En 20 carreras simuladas por caso, 80/80 vueltas válidas; con escalas malas (+3 %, −4 %) también,
pero con reintentos y pits de hasta 19 s en la primera vuelta. Por eso conviene calibrar en el calentamiento.

## 5d. Puente MQTT y tablero

Detalle en `docs/fase5_puente.md`. `puente_web` traduce entre ROS y el contrato MQTT y sirve el
tablero del equipo en :8080. Probado en la laptop contra el **Race Control real del curso**
(`pc-race`) con `herramientas/carrera_laptop.py`: nos contó la vuelta como válida, 0 mensajes
inválidos, nunca OFFLINE. El enlace usa una sonda QoS 1 confirmada por el broker: al cortar el
broker, el carrito frena en ~1,1 s (la regla pide 1,5 s; medido en la laptop el 10 dic).

## 6. Estación: la estrategia de cambio

`estacion/app_equipo/`: Python puro, sin ROS ni MQTT. `EstrategiaCambio.cambiar(pose, pieza_trae)`
deduce el rol de lo que trae el carrito, ubica la cuna en el marco del brazo compensando
(dx, dy, dth) y mueve el brazo. `BrazoSimulado` permite probar sin hardware.

**Lo que mostraron las pruebas de la estrategia:** E2 y E3 hacen dos tomas y dos entregas
(retirar la pieza que llega, dejarla en la bandeja, tomar la nueva del almacén, dejarla en la cuna):
12 movimientos del brazo. Con un modelo simple sin latencia de órdenes:

| Velocidad del efector | E1 y E4 | E2 y E3 |
|---|---|---|
| 0,10 m/s | 8–10 s | 16–20 s |
| 0,20 m/s | 4–5 s | 9–11 s |
| 0,40 m/s | 3 s | 6–7 s |

Con el pit limitado a 10 s, **E2 y E3 son el cuello de botella** aunque el carrito acople perfecto.
Hay que medir el JetCobot real y preguntar al docente (sección 8). Ideas: almacén y bandeja pegados
a la cuna, altura de paso mínima, brazo esperando sobre la cuna, velocidad máxima que permita el guardián.

## 7. Fases de trabajo

| Fase | Entregable | Criterio de salida | Rúbrica |
|---|---|---|---|
| **0. Base** | Repo, submódulo del curso, red y NTP; **Race Control del curso + broker corriendo en la laptop** como banco de pruebas | `pytest` en verde; el simulador del curso (`simulador_carritos.py`) completa una tanda local | — |
| **1. Visión** | `vision_tag` + calibración (`docs/fase1_vision.md`) | 20 mediciones a 28 cm: desviación < 0,5 cm y < 0,5°; sesgo < 1 cm contra la regla | Pit |
| **2. Un tramo** | `piloto` NAVEGANDO + ACOPLANDO | D1→D2 diez veces, 10/10 dentro de 4 cm y 6° tras acople | Pit, Tanda |
| **3. Vuelta en seco** | FSM completa contra Race Control local y estaciones simuladas | 4 vueltas **válidas en el tablero de Race Control**, 0 intervenciones | Tanda, Autonomía |
| **4. Estación** | `app_equipo` con la geometría medida | En laboratorio: 20 cambios con ±4 cm de error, ≥ 19 ok, tiempo medido por rol | Estación |
| **5. Tablero y evidencia** | Extender `tablero_web` del curso; CSV y video | Bloques de la sección 8 del reto; evidencia completa | Tablero, Evidencia |
| **6. Integración** | Despliegue del curso en las 4 estaciones | 3 tandas completas de ensayo con datos guardados | todos |
| **7. Cierre** | Predicción firmada, informe, tag `v1.0-final` | Predicción hecha con datos de la fase 6 | Informe, Defensa |

Las fases 1, 4 y 5 son independientes. La 5 depende de que llegue la plantilla del carrito.

**Reparto propuesto:** A visión y pit · B navegación (piloto) · C estación (`app_equipo`) · D red, web y datos.

## 8. Preguntas para el docente

1. **¿Un equipo por tanda o varios a la vez?** El reto dice uno por tanda; Race Control acepta una
   lista de `equipos` y el doc 04 habla de hasta 10 por tanda con 4 estaciones. Con varios carritos
   en pista cambian el tráfico, los turnos de estación y los choques.
2. **Tiempo del cambio en E2 y E3.** Dos tomas y dos entregas no parecen caber en 10 s de pit.
   ¿El límite de 10 s se mantiene? ¿Cuál es el tiempo máximo del supervisor?
3. **¿Cuándo llegan las plantillas** (`plantilla_equipo/` con `BrazoJetCobot` y la del carrito)?
   La firma exacta del brazo y los tópicos ROS de la plantilla fijan nuestro código.
4. **ID de los tags.** El reto dice ID = número de estación (1–4); los ejemplos del repo son 0–3.
5. **`ROS_DOMAIN_ID`.** El laboratorio usa 20; el contrato pide el número de equipo.
6. **Credenciales MQTT** del usuario `carrito05` y quién las entrega.
7. Posiciones del almacén y de la bandeja de recepción respecto a cada brazo, y velocidad máxima del guardián.
8. Fecha de la carrera.

## 9. Riesgos

| Riesgo | Efecto | Mitigación |
|---|---|---|
| Cambio de pieza lento en E2 y E3 | pit > 10 s, vueltas inválidas | medir pronto; optimizar trayectorias; pregunta 2 |
| Error lateral de 7 cm por 2° de rumbo en 2,0 m | acoples largos, rechazos de la estación | sostener rumbo con IMU u odometría visual |
| Plantillas del curso tardan | código que hay que adaptar a última hora | núcleo sin ROS (`core/`, `app_equipo`); nombres de tópico ya alineados |
| Reloj desfasado (pasó en RC-1) | vueltas inválidas: la ventana tolera solo 1 s | NTP de Race Control antes de cada tanda; verificar el desfase |
| Tag desenfocado a 28 cm | sin medición → FALLA | fase 1 lo prueba primero |
| Antena roza la mesa (12,4 vs 14 cm) | intervención física | medir en la mesa real en la fase 2 |
| Varios carritos en pista a la vez (si se confirma) | choques, estaciones ocupadas | pregunta 1 |
