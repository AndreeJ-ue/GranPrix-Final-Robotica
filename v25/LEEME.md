# V2.5 (Diego): avance en simulación

Es una copia del código de `GranPrix_CapyTown_V25_LABORATORIO/robotica/capytown_final` del 2 de diciembre de 2026, **sin** los respaldos `.bak`, sin `evidencias/` (63 MB, siguen en el ZIP) y sin `diagnostico_granprix.txt`. El simulador Yahboom está en `../simulador/`.

Las guías (`guias_v25/`) usan las rutas `~/robotica/capytown_final` y `~/robotica/microrospi5pc`. En este repo esas rutas pasan a ser:
- `~/robotica/capytown_final` → `v25/`
- `~/robotica/microrospi5pc` → `simulador/`

Las pruebas se corren desde esta carpeta: `python -m unittest discover -s pruebas` (196).

## Qué se sigue usando y qué no

El detalle y el porqué están en [../docs/estado_integracion.md](../docs/estado_integracion.md), sección "Qué cambia respecto a V2.5".

- **Se usa:**
  - el simulador con RViz;
  - Race Control y el broker (guías 03 y 04);
  - `carrito/tags_virtuales.py`, para generar los tags en el simulador;
  - las estaciones virtuales, que hay que pasar a los tópicos oficiales `granprix/estacion/N/...` con el equipo 5;
  - el tablero (`web/`).
- **Ya no se usa para el carrito:** `carrito/tanda_vision.py` y la corrección lateral `--guiado` con `linear.y`. El carrito real es diferencial y no se desplaza de costado. La navegación pasa a ser `../carrito/capytown_carrito` (piloto), que corre igual en el simulador y en el carrito.
