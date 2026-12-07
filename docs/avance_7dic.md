# Avance del 7 de diciembre: el carrito real en el laboratorio

Resumen para el equipo de lo que se probó con el carrito (`roscar9`), lo que se encontró y lo que
se cambió en el paquete `capytown_carrito`. El paso a paso del día y los comandos están en
[lunes_carrito.md](lunes_carrito.md). El brazo no estuvo disponible: las estaciones las simula
`banco` dentro del carrito.

## En una línea

El primer pit real en E1 ya se completa (mide, pide, `banco` cambia y sale con la pieza A). Las
vueltas todavía no: el carrito falló al salir hacia E2 porque `/odom` dejó de cambiar.

## Qué se probó y qué salió

| Bloque | Resultado |
|---|---|
| 0 · Preparar el carrito | ✅ Hora, instalador, `liberar_eq05.sh`. Tras cada reinicio de la Pi hay que repetirlo |
| 1 · Visión | 🟡 Detecta siempre el tag (ID 1 = E1). Posición confiable; **el giro no** (ver abajo) |
| 2 · Escalas e IMU | ✅ Giro cerrado con `/odom`: +90 → 88,8°. Rectas buenas: 1,87 m de `/odom`, 2–4 cm de desvío. ❌ La IMU no entrega giróscopo |
| 3 · Vigilante (ruedas en el aire) | ✅ Los 5 puntos (E-STOP, sin enlace, sin orden, recorte) |
| 4 · Vueltas con `banco` | 🟡 Pit de E1 OK. FALLA al salir hacia E2: `/odom` congelada, giró 2,5 vueltas en el sitio |
| 5 · Race Control del curso | ⏳ No empezado |

## Lo que se encontró en el carrito real

1. **El tag mide 6 cm**, no 3 cm (medido con regla en la pista). Centro a 5,5 cm del piso, a 38 cm
   de la cruz.
2. **La focal de la cámara estaba mal.** Con el carrito en la cruz y a 20 y 40 cm detrás (cinta),
   las distancias salían ×1,21. Las dos K disponibles (tablero V2 y nominal) dan la misma focal
   real: **fx 1066, fy 1071**. Con eso, 20 y 40 cm se leen 19,7 y 40,4 cm.
3. **La cámara no ve el giro del carrito.** Con el tag de 6 cm, solvePnP lo lee siempre "de
   frente": el carrito corrido 5 cm y el carrito girado 10° se leen igual, con el signo del giro
   al revés. Esto hacía que el acople retrocediera en curva hasta perder el tag. El ajuste en el
   piso tampoco calza (11–14 px), aun con el cabeceo de la cámara (~8° hacia abajo, medido).
4. **El carrito gira ~0,82 de lo comandado** (90° → ~74°) y varía ±6° entre giros: girar por
   tiempo no sirve. La odometría sí acierta (calibrada en RC-0: 357° reales contra 361°).
5. **La IMU publica `angular_velocity` = 0** en los tres ejes y a veces se corta.
6. **`/odom` falla a ratos**: saltos (−15 m y +54° en una recta de 2 m) y congelamientos (pose
   quieta mientras el carrito gira). Hay un solo publicador (`odom_corrector`), así que la causa
   está en `/odom_raw` (ESP32 / micro-ROS). La IMU, que viene por el mismo camino, también se
   cortaba.
7. **Zona muerta de giro**: en el sitio, por debajo de ~0,2 rad/s no gira (ya medido en RC-1).
8. **Batería**: bajó de 7,5 a 6,6 V en la tarde. Con la batería baja los motores responden peor.
9. **Al reiniciarse la Pi**, `capytown-stack.service` vuelve a levantar `tablero_node` (puerto
   8080) y `pit_real_node` (`/pit/*`, `/cmd_vel`), y la hora vuelve a desfasarse.

## Qué se cambió en el paquete

| Cambio | Dónde | Por qué |
|---|---|---|
| `lado` 0,06, altura 0,055, cámara a 12 cm y 8 cm, **K con fx 1066 / fy 1071**, `D = 0`, `error_max_px 15`, `en_plano: false` | `config/vision.yaml` | Hallazgos 1 y 2. La `D` del tablero (k1 = −0,89) no es creíble |
| **Giro cerrado con `/odom`** (`giro_odom: true`): termina cuando `/odom` llega al rumbo pedido; mínimo 0,25 rad/s | `logica_piloto.py`, `carrito.yaml` | Hallazgos 4 y 7. Es lo que funcionó en RC-0/RC-1 |
| **Rumbo de la recta con `/odom`** (`k_rumbo` 2) en vez de la IMU | ídem | Hallazgo 5 |
| **Rumbo de las lecturas del tag desde `/odom`** (`rumbo_vision: false`): del tag se usa solo la posición. El error de rumbo de `/odom` se corrige en cada tramo con la dirección real del recorrido | ídem | Hallazgo 3. Al inicio se supone el carrito **alineado en la cruz de E1** |
| **Filtro de saltos de `/odom`**: descarta pasos de más de 15 cm o 30° | `logica_piloto.py` | Hallazgo 6 |
| **Sin `/odom` por 0,5 s, quieto**; si girando 1,5 s `/odom` avanza menos de 8°, FALLA ("giro sin respuesta de /odom") | ídem | Hallazgo 6 (las 2,5 vueltas) |
| El acople gira en el sitio a ≥ 0,25 rad/s | `acople.py` | Hallazgo 7: se quedaba trabado alineando los últimos grados |
| `ca_inicial` 0,82; límites de la recalibración 0,70–1,30 | `carrito.yaml`, `calibracion.py` | Hallazgo 4 (con giro cerrado ya casi no influye) |
| `prueba_tramo -p cerrado:=true` | `prueba_tramo.py` | Probar el giro y la recta como el piloto |
| `diag_vision.py`: dice en qué paso se descarta cada foto; `--cabeceo`, `--resumen` | `carrito/scripts/` | Diagnóstico en el carrito sin ROS |
| Ctrl+C sin trazas de error; log de arranque con el modo de giro | `piloto.py`, `vigilante.py` | Limpieza |

## Simulación con un carrito como el real

`core/mundo.py` ahora modela lo encontrado: giro 0,82, zona muerta 0,2 rad/s, ruido de giro, tag
leído "de frente", saltos, cortes y congelamientos de `/odom`. 10 tandas por caso:

| Caso | Vueltas válidas |
|---|---|
| Como antes (giro por tiempo, rumbo de la visión), con el tag "de frente" | 0/40 |
| Giro y rumbo con `/odom`, rumbo de las lecturas desde `/odom` corregido por tramo | **40/40** |
| Ídem, con saltos de `/odom` | 40/40 |
| Ídem, con 2 % de error de giro en `/odom` | 40/40 |
| Ídem, con 1 cm de ruido en la posición del tag (10 veces lo visto) | 20/40 |
| Corte de `/odom` de 4 s en plena recta | espera quieto y termina |
| `/odom` congelada al girar | FALLA en menos de 10 s, sin dar vueltas |

**129 pruebas** del carrito y 16 de la estación pasan.

## Pendiente, en orden

1. **Causa de los cortes de `/odom`**: mirar `ros2 topic hz /odom_raw` mientras corre. Si se corta:
   batería, cable o `sh ~/reset_esp32.sh` en la Pi (RC-0).
2. **Instalar el paquete de hoy** (129 pruebas) y repetir el bloque 4: E1 → E2, una vuelta, cuatro.
3. **Visión fina** (después): medir lente → tag y la pose real en la cruz para `T`/montaje (queda
   un desfase de 2–4 cm en la cruz), y fotos nuevas del tablero para la distorsión.
4. `cd_inicial` con cinta (las rectas de `/odom` dieron 1,87 m de 2,00 comandados).
5. Race Control del curso (bloque 5), cuando habiliten el broker.
6. Con el brazo: tiempos reales de cambio en E1 y E2 (Sergio) para el modelo de Diego.

## Para el informe

- Cambio respecto al lazo abierto del reto: giro y rumbo cerrados con `/odom` (permitido si se
  documenta). Justificación con números: el giro por tiempo da 64–76° para 90°; cerrado, 88,8°.
- La cámara no resuelve el giro con un tag de 6 cm a 30–70 cm: se usa solo su posición.
- Todo lo que está "simulado" y lo que está "probado en el carrito" va separado (tabla de arriba).
