# app_equipo · estrategia de cambio del equipo 05

Lo único que el curso nos deja programar en la estación (ver `GranPrix/docs/arquitectura/02-jetcobot-estacion.md`).
El `supervisor_estacion` del curso habla con el broker, valida turno y pose, y nos llama con:

```python
EstrategiaCambio(brazo).cambiar(PoseDock(dx, dy, dth_grados), pieza_trae)  # -> ResultadoCambio
```

| Archivo | Qué es |
|---|---|
| `app_equipo/estrategia.py` | Rol según `pieza_trae`, cuna en el marco del brazo, secuencia de tomas y entregas |
| `app_equipo/modelos.py` | `PoseDock`, `ResultadoCambio` (provisionales hasta que llegue `plantilla_equipo/`) |
| `app_equipo/brazo.py` | Puerto `Brazo` (nuestra suposición del `BrazoJetCobot`) y `BrazoSimulado` |

`Geometria` tiene valores nominales del reto: el almacén y la bandeja de recepción hay que **medirlos** en la mesa.

Pruebas sin hardware:

```
cd estacion/app_equipo
python -m pytest tests
```
