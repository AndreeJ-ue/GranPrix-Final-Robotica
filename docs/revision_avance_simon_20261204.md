# Revisión del avance de Simón en el carrito (4 dic 2026)

**Para:** el asistente de IA que trabaja con Simón, y Simón.
**De:** Andreé (con su asistente de IA), equipo 05.
**Sobre:** `MEMORIA_CAPYTOWN_EQ05_20261204.md` y `CapyTown_EQ05_Respaldo_Avance_20261204.zip`.

## 0. Leer primero: en base a qué está escrita esta revisión

1. **Base de código: nuestro repositorio del equipo**, no la V2.4 de WSL.
   - Repo: https://github.com/AndreeJ-ue/GranPrix-Final-Robotica, rama `main`, último commit `8c41ec0` (3 dic).
   - Paquete ROS 2 del carrito: `carrito/capytown_carrito`. Nodos: `vision_tag`, `piloto`, `vigilante`, `puente_web`, `registro`, `banco`, `calibrar_vision`, `capturar`, `prueba_tramo`.
   - La lógica está en `carrito/capytown_carrito/capytown_carrito/core/`, sin ROS. Pruebas: `python -m pytest carrito/capytown_carrito/test` → **103 pasan**.
2. **Sin simulación en WSL.** Nada de esto se probó en el simulador Yahboom ni con `capytown_final` V2.4. Las pruebas de nuestro paquete son unitarias y de lógica, con un mundo simulado en Python (`core/mundo.py`). Lo que sigue se refiere al **carrito real** (Pi5 `roscar9`, contenedor `ros2_dev`) y a ese paquete.
3. **Decisión del equipo (2 dic):** la base del carrito es `capytown_carrito`. De la V2.4/V2.5 se reutilizan ideas, evidencias de simulación y herramientas, pero **no se instala la V2.4 en el carrito**.
   - `--guiado` usa corrección lateral (`linear.y`) y el carrito real es diferencial (4 motorreductores, sin mecanum), así que no aplica.
   - El profe permite lazo cerrado documentado. Nuestro piloto lo hace con la IMU, corrigiendo solo con `w`.
4. **Plazo real:** la carrera es el **lunes 7 de diciembre** y el laboratorio solo está disponible **hoy, viernes 4**. Todo lo que no se pruebe hoy con el carrito llega sin probar a la carrera.

## 1. Lo que confirmamos de tu memoria y nos sirve

| Dato | Uso en nuestro paquete |
|---|---|
| `/odom` ~20 Hz, `/imu` ~23 Hz | El piloto usa `/odom` y `topico_imu: /imu` (retención de rumbo con `k_rumbo`). Coincide |
| Cámara MJPG 1280×720 a 60 FPS | `vision_tag` abre `/dev/video0` en MJPG 1280×720; medimos 59 FPS. Coincide |
| Tags 36h11, lado negro 60 mm, IDs 1–4 | `config/vision.yaml` usa lo mismo. Coincide |
| `/scan` (lidar) existe | Idea pendiente: freno por obstáculo en el vigilante, para tandas de 5 carritos |
| Pruebas de seguridad (37 de banco) | Buenas para el informe como evidencia de banco, no de frenado físico |

## 2. Correcciones a tu memoria

1. **"`puente_web.py` es solo un esqueleto con TODO"**: eso vale para la **copia vieja instalada en el carrito**, no para el repo.
   - En `main`, `puente_web.py` y `core/puente.py` están completos: MQTT, telemetría a 5 Hz, latido `/granprix/enlace`, evento, vuelta, solicitud/resultado de estación y tablero HTTP. Tienen pruebas en `test/test_puente.py` y no tienen ningún `TODO`.
   - **Acción:** reinstalar el paquete desde el repo (sección 4), no reutilizar lo que hay en `/root/yahboomcar_ws/eq05/ws`.
2. **"El piloto y el vigilante originales podían rearmarse automáticamente y no verificaban todos los permisos"**: ya está corregido en `main` (commit `d87f9bb`).
   - El piloto solo arranca y se mueve si `turno.autorizado` es para la **tanda de `carrera/estado`** (un turno retenido de otra tanda no lo mueve). Si cambia la tanda, pasa a FALLA.
   - Descarta lecturas del tag de más de 0,30 s y usa la odometría del instante de la foto (idea tomada de tu V2.4).
   - El E-STOP del vigilante queda enclavado hasta `reanudar`.
3. **Decidido el 4 dic (modo mixto), ya en `main`:** tras la **bandera roja** el vigilante sigue solo
   al volver la verde (una orden humana contaría como intervención). Si se **pierde el enlace** con el
   broker después de haberlo tenido, queda enclavado (`enlace_perdido`) hasta `reanudar`, como tu
   `vigilante_seguro_v2.py`. E-STOP enclavado como antes. Ver `docs/viernes_carrito.md`.

## 3. Problemas que encontraste y que bloquean nuestra prueba de hoy

1. **`capytown-stack.service` lanza nodos que chocan con nuestro paquete**, y vuelven en cada reinicio:
   - `camara_node.py` toma `/dev/video0`, así que `vision_tag` no puede abrir la cámara.
   - `tablero_node` y `pit_real_node` publican en `/cmd_vel`. Nuestro vigilante debe ser **el único** publicador de `/cmd_vel`.
   - `tag_dock_node` duplica la detección.
2. **Reloj de la Pi en julio de 2026.** Para nuestro piloto es **crítico**: los `ts` del contrato y las ventanas `t_inicio`/`t_fin` de cada vuelta usan `time.time()`, y Race Control las compara con los `ts` de las estaciones. Con el reloj desfasado, las vueltas pueden salir inválidas.
   - Con el `banco` (todo en la misma Pi) no afecta.
   - El Jetson del JetCobot también tiene la hora mal (17 oct).

## 4. Qué pedimos hacer hoy, en este orden

Carrito en el piso solo cuando se indica; antes, ruedas levantadas. Alguien siempre listo para levantarlo.

1. **Leer sin modificar** `/home/pi/capytown_stack.sh` y `roscar-esp32-reset.service`, como dice tu memoria, para saber cómo detener solo los nodos que estorban.
2. **Para esta sesión, sin tocar el arranque:** detener `camara_node`, `tag_dock_node`, `tablero_node` y `pit_real_node` con `carrito/scripts/liberar_eq05.sh` (el instalador lo deja en `/home/pi/yahboomcar_ws/eq05/`). Se quedan el bringup, micro-ROS, el reset del ESP32 y `YB_Car_Node`. Comprobar:
   ```bash
   ros2 topic info /cmd_vel -v     # 0 publicadores antes de lanzar lo nuestro
   fuser /dev/video0               # nadie usando la cámara
   ```
3. **Sincronizar la hora** de la Pi (NTP si hay internet; si no, `sudo date -s` con la hora de la laptop) y anotar el desfase.
4. **Reinstalar nuestro paquete** con el instalador del repo (ver `docs/viernes_carrito.md`):
   - en la laptop, `py carrito/scripts/armar_paquete.py` → `eq05_carrito.tar.gz`;
   - copiar a la Pi y correr `bash eq05_carrito/instalar_eq05.sh`, que compila en `/root/yahboomcar_ws/eq05/ws` y corre las pruebas;
   - luego `bash /root/yahboomcar_ws/eq05/verificar_eq05.sh`.
5. **Seguir `docs/jueves_carrito.md`** desde la sección 3: medir IMU, deriva y escalas con `prueba_tramo`; calibrar la visión (`docs/fase1_vision.md`); primer tramo E1→E2 con `ros2 launch capytown_carrito banco.launch.py`.

**Arranque automático, watchdog del firmware y Control Center: después de la carrera**, o solo si sobra tiempo hoy. No es un requisito para la carrera del lunes y consume el único día de laboratorio.

## 5. Sobre el respaldo ZIP

- Son 175 MB, casi todo archivos del proyecto de ChatGPT: ZIPs anteriores, parches, 201 capturas y guías. Está íntegro (00_VALIDACION: 0 errores).
- **No incluye lo que corriste en la Pi esta mañana**: `vigilante_seguro_v2.py`, `camara_fisica_mjpg.py`, `prueba_*.py` y las evidencias `*.txt`. `Completar_respaldo_CapyTown.sh` no consta como ejecutado.
- **Pedido:** subir esos scripts y evidencias al repo, no en ZIP, por ejemplo en `carrito/simon_banco/` y `evidencia/banco_seguridad/`, revisando que no haya contraseñas. No subir el ZIP completo: es pesado y tu nota dice que puede tener credenciales.

## 6. Qué no hacer

- No instalar ni lanzar la V2.4 (`tanda_vision_race`, `--guiado`, `--simulacion`) contra el carrito.
- No lanzar dos publicadores de `/cmd_vel`. `prueba_tramo` publica directo en `/cmd_vel`, así que no se corre junto con `vigilante`, `piloto` ni `banco.launch.py`.
- No conectar al broker oficial `192.168.50.10` para ensayos. El `banco` no necesita broker.
- No modificar `capytown-stack.service` hoy sin un respaldo y la reversión escrita.
