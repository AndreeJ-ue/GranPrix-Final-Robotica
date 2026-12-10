# brazo_mqtt · la estación del equipo 05 en cada JetCobot

Conecta el código del brazo de Sergio con el carrito por MQTT, con el contrato del curso. Corre en
el JupyterLab de cada brazo: una estación por brazo, E1 a E4.

| Archivo | Qué hace |
|---|---|
| `estacion_brazo.py` | La estación: escucha `granprix/estacion/<N>/solicitud`, valida la pose (≤ 4 cm, ≤ 6°), publica `CAMBIANDO`, llama al brazo y responde el `resultado` con la pieza que dejó. Publica su estado (retenido) cada 1 s y deja `OFFLINE` si se cae |
| `cambio_sergio.py` | Arma `cambio(pieza_trae, pose)` con las funciones del notebook de Sergio: E1 deja A en la cuna; E2 y E3 cambian (A→B, B→C); E4 retira C |
| `estaciones_simuladas.py` | Las 4 estaciones con el brazo simulado (responden tras N s), para probar sin brazos |
| `tests/` | 21 pruebas sin broker ni brazo: `python -m pytest estacion/brazo_mqtt/tests` |

## Qué hace cada estación

| Estación | El carrito llega con | El brazo |
|---|---|---|
| E1 | nada | toma una pieza del **almacén** y la deja en la **cuna** (coordenadas guardadas con `registrar_cuna`) |
| E2 | A | ve el cubo con su cámara, lo saca, lo deja en **ANGULOS_DEJAR**, toma B del almacén y la deja donde estaba A |
| E3 | B | igual que E2, con C |
| E4 | C | ve el cubo, lo saca y lo deja en **ANGULOS_DEJAR** |

El cambio lo dispara la **solicitud del carrito**, no la detección de movimiento del notebook original.
Si el brazo falla (no ve el cubo, la garra cierra vacía, falta la cuna de E1), la estación responde
`ok=false` y el carrito reintenta.

## En el JupyterLab del brazo

1. Subir a la carpeta del notebook (botón ↑ de JupyterLab): `estacion_brazo.py`, `cambio_sergio.py` y
   `paho_mqtt-2.1.0-py3-none-any.whl` (está en `carrito/scripts/ruedas/` del repo).
2. Instalar paho-mqtt si falta (una celda):
   ```python
   %pip install paho_mqtt-2.1.0-py3-none-any.whl
   ```
3. Correr las celdas de Sergio **sin** la última línea `main(mc, cap)`: tienen que quedar `mc` y `cap`.
4. Con el carrito parado en la cruz y un cubo en la cuna (una vez por estación):
   ```python
   from cambio_sergio import crear_cambio, registrar_cuna
   registrar_cuna(globals(), n=1)      # cambiar n por el número de la estación
   ```
5. Arrancar la estación (cambiar `n` y la IP del broker):
   ```python
   from estacion_brazo import Estacion
   est = Estacion(n=1, broker="IP_DEL_BROKER", cambio=crear_cambio(globals(), n=1))
   est.iniciar()
   ```
   Para probar sin mover el brazo: `Estacion(n=1, broker="...", simular=6.0)`.
6. Ver qué hace: `est.estado()`. Parar: `est.detener()`.

**No** correr `main(mc, cap)` al mismo tiempo: el brazo lo movería la detección de movimiento y la
estación a la vez.

## Probado

- Con un broker local, las 4 estaciones simuladas y el carrito simulado de
  `herramientas/carrera_laptop.py --sin-estaciones`: una vuelta completa, E1 deja A, E2 cambia A por B,
  E3 B por C y E4 retira C (9 dic).
- Con el brazo real: **todavía no**. Ver `docs/plan_lab_10dic.md`.
