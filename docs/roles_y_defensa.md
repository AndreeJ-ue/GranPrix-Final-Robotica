# Equipo 05 · Roles y qué defiende cada uno (7 dic 2026)

Cada integrante explica lo que hizo, con sus números y sus límites. Regla para todos: **decir
claramente qué está probado en simulación, qué en banco y qué en el carrito real.** Lo físico
completo (una vuelta real con pits) todavía no está acreditado.

## La idea que defendemos como equipo

1. **Una sola arquitectura**, la del curso: MQTT solo entre máquinas, ROS dentro de cada máquina.
   El carrito mide su pose con el AprilTag y la manda a la estación. El brazo no usa cámara en la
   carrera.
2. **Lazo abierto como pide el reto, más correcciones documentadas:**
   - giro φ/ca y recta L/cd hasta 15 cm antes de la cruz;
   - entrada final guiada por el tag;
   - recalibración de cd y ca en cada parada;
   - rumbo sostenido con la IMU, solo con `w` (el carrito es diferencial).

   El profe permitió el lazo cerrado documentado.
3. **Seguridad en capas.** El vigilante es el único que publica `/cmd_vel`:
   - E-STOP enclavado;
   - tras la bandera roja sigue solo;
   - si se pierde el enlace queda enclavado hasta `reanudar`;
   - recorte a 0,20 m/s y 0,8 rad/s.

   El piloto, además, solo se mueve con el permiso de la tanda en curso.
4. **Todo probado antes de tocar el carrito:** 108 pruebas del paquete y simulación con las reglas
   de Race Control (4/4 vueltas válidas, 445,5 s, 0 intervenciones). Simón la reprodujo en la Pi.

## Roles

| Integrante | Rol | Qué defiende | Números para citar | Límites que debe decir |
|---|---|---|---|---|
| **Andreé** (Guillermo Andreé Julca Del Campo) | Integración y software del carrito | Arquitectura del paquete `capytown_carrito`: piloto, acople con el tag, recalibración cd/ca, IMU, vigilante, puente MQTT, contrato, estaciones compartidas (`EN_COLA`). Repositorio y documentación | 108 pruebas; simulación 20/20 tandas y 80/80 vueltas válidas; error al llegar 1,7 → 0,8 cm con el acople; con 150 ms de latencia, 0 reintentos (antes 42) | Simulación en Python, no en el carrito; la visión real aún no está calibrada |
| **Simón** (Máximo Simón Contreras Salcedo) | Simulación con Race Control y puesta en marcha del carrito | V2.4 en WSL con el `pc-race` real: 4 vueltas aceptadas por el juez. Pruebas de seguridad. Carrito: instalación, sensores, cámara, calibración de visión, servicio de arranque | 4/4 vueltas aceptadas (7:20 con ruido medio); frena en 0,12 s si cae el broker y en 0,09 s con roja; latencia de tags 240 → 21 ms; 37 comprobaciones de banco | Sus vueltas usaron `--guiado` (corrección lateral, solo simulador); el watchdog del firmware no está verificado |
| **Sergio** (Sergio Giovanni Jacobo Jauregui) | JetCobot físico | Control del brazo: calibración cámara→brazo, secuencia de agarre, recogida del cubo. **Compite por ser el control que se sube a los brazos del salón** | Error medio de la calibración (anterior: 23,5 mm; dar el nuevo); tiempo real de un cambio E1 y E2 | Usa cámara y `pymycobot` directo: en la carrera el supervisor del curso es el dueño del brazo |
| **Diego** (Diego Andrés Tito Salas) | Estación y brazo en simulación | `app_equipo` V2: inventarios A/B/C, duplicados, secuencia de 16 cambios, presupuesto de tiempo. También el laboratorio V2.5 | 47 pruebas; 16/16 cambios con las poses de la simulación de Simón; E2/E3 ≈ 20 s **con 0,10 m/s supuesto** (a 0,30 m/s, 8,3 s) | Los tiempos son un modelo; hay que actualizarlo con lo que mida Sergio |
| **Ernesto** (Ernesto Alonso Anchi Cristóbal) | Marcadores y patrones | AprilTags 36h11 de las estaciones (IDs 1–4) y patrón de calibración; medidas de montaje en la pista | Lado del cuadrado negro medido; posición tag–cruz (38 cm) | Confirmar el tamaño real impreso: hay una medición de 3 cm contra 6 cm nominal |

## Preguntas que pueden hacer y quién responde

| Pregunta | Responde |
|---|---|
| ¿Por qué cambiaron el lazo abierto? | Andreé: el reto lo permite documentado; IMU solo con `w`; tabla de deriva con y sin IMU |
| ¿Cómo saben que una vuelta es válida? | Andreé o Simón: misma regla que Race Control (E1–E4 en orden dentro de [t_inicio − 1 s, t_fin + 1 s]) |
| ¿Qué pasa con bandera roja o si se cae la red? | Simón (sus tiempos medidos) y Andreé (modo mixto del vigilante) |
| ¿Por qué el pit de E2/E3 es largo? | Diego (modelo) y Sergio (tiempo real) |
| ¿Qué falló en el carrito real? | Simón: lo que vio y por qué; no esconderlo |
