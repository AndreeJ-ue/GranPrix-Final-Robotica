# Sergio · Los 4 brazos con tu código (en el lab)

Tu código del 7 dic (`estacion/lab_brazo/sergio_0712_notebook.txt`) ya hace el cambio completo.
Lo único nuevo es **quién lo dispara**: la solicitud del carrito por MQTT en vez de la detección de
movimiento, y los tres casos del reto (E1 solo deja, E2/E3 cambian, E4 solo retira). Eso está en
`estacion/brazo_mqtt/cambio_sergio.py`, que usa **tus funciones sin copiarlas** (`recoger_cubo`,
`buscar_qr_estable`, `localizar_cubo`, `objetivo_garra`, `ir_a_angulos`, `mover_coords`, constantes).

## Por brazo (E1, E2, E3, E4), en este orden

| Paso | Qué | Listo cuando |
|---|---|---|
| 1 | Abrir su JupyterLab, correr tus celdas **sin** `main(mc, cap)` | `mc` y `cap` existen, el visor muestra la cámara |
| 2 | `T_BASE_CAM`: suponemos que los 4 brazos son iguales. Usar tu `T_BASE_CAM` actual (o calibrar **un** brazo con `calibrar_T_base_cam(mc, cap, n_puntos=8)`) y copiarla a los otros 3 | Error medio < 10 mm en el calibrado. **Adicional:** si en el paso 5 un brazo no acierta al cubo, calibrar ese brazo por separado |
| 3 | Revisar `POSE_MONITOREO`: con el carrito parado en la cruz, el tag del cubo en la cuna se ve en el visor | Se ve el cubo entero |
| 4 | `ANGULOS_ALMACEN` y `ANGULOS_DEJAR` para la mesa de esa estación | El brazo toma del almacén y suelta a un costado sin chocar |
| 5 | Prueba de toma: carrito en la cruz, cubo en la cuna, `objetivo_garra(localizar_cubo(buscar_qr_estable(cap)[1]))` | x, y dentro del rango; el brazo baja al cubo sin tocar el carrito |
| 6 | `registrar_cuna(globals(), n=N)` (carrito en la cruz, cubo en la cuna) | Crea `cuna_estacionN.json`. Solo hace falta de verdad en E1 |
| 7 | En seco, sin MQTT: `cambio = crear_cambio(globals(), n=N)` y `cambio(PIEZA, (0, 0, 0))` con PIEZA = None (E1), "A" (E2), "B" (E3), "C" (E4) | Hace la secuencia completa y vuelve a monitoreo. **Medir el tiempo** |
| 8 | Arrancar la estación: ver `estacion/brazo_mqtt/README.md` paso 5 | `est.estado()` dice conectado |

**Cronometrar el paso 7 en cada brazo.** Mañana no importa que sea lento (el carrito espera hasta
120 s por cambio); el tiempo sirve para acortarlo después, subiendo `VEL_MOV` y `VEL_MOV_FAST` o
bajando `TIMEOUT_BUSQUEDA_QR`.

## Cuidado

- **No** correr `main(mc, cap)` y la estación a la vez: dos cosas moverían el brazo.
- Un solo kernel por brazo: si otro notebook tiene abierto `/dev/ttyUSB0` o la cámara, falla al abrir.
- El brazo tiene que terminar **fuera del camino del carrito** (`ir_a_pose_monitoreo`): la estación
  avisa "listo" al carrito apenas termina tu función, y el carrito arranca.
- En E1 el carrito llega vacío: la cuna se toma de `cuna_estacion1.json`. Si el carrito queda
  1–2 cm corrido, la pieza cae 1–2 cm corrida en la cuna. Si eso no entra en la cuna, avisar.
- Tu `objetivo_garra` limita x a 80–280 mm e y a ±250 mm: si la cuna queda fuera, mover la mesa o
  el brazo, no el límite.
