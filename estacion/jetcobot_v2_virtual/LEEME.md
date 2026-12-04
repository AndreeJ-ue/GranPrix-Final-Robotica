# JetCobot V2 virtual (Diego, 4 dic 2026)

Avance de Diego sobre nuestra `estacion/app_equipo`, copiado tal cual del ZIP
`JetCobot_GranPrix_EQ05_V2_Virtual.zip`. Su explicación está en
[ENTREGA_JETCOBOT.md](ENTREGA_JETCOBOT.md). Todo es simulación offline: no usa el brazo, MQTT ni ROS.

```
cd estacion/jetcobot_v2_virtual
python -m pytest tests          # 47 pruebas
```

## Qué trae

- Inventarios A/B/C por estación (`app_equipo/inventario_virtual.py`).
- Adaptador, sesión y carrera virtual con duplicados, errores y límite de tiempo
  (`adaptador_offline.py`, `sesion_offline.py`, `carrera_virtual.py`).
- Reproducción de las 16 poses de la carrera simulada de Simón (`evidencias/capytown/`).
- Notebook con los gráficos de inventario por vuelta (`JetCobot_GranPrix_Virtual.ipynb`).

`app_equipo/estrategia.py`, `brazo.py`, `modelos.py` y `tests/test_estrategia.py` son **idénticos** a
los de `estacion/app_equipo`.

## Cómo leerlo (revisión del 4 dic)

1. **Los ~20 s de E2/E3 no son una medición.** Salen de `BrazoSimulado`, que supone 0,10 m/s del
   efector. E2/E3 hacen 12 movimientos (1,78 m) y 6 de garra:

   | Velocidad supuesta | E1 / E4 | E2 / E3 |
   |---|---|---|
   | 0,10 m/s | 9,6 s | 20,2 s |
   | 0,20 m/s | 5,4 s | 11,3 s |
   | 0,30 m/s | 4,0 s | 8,3 s |

   Hay que medir la velocidad real del JetCobot y preguntar al profe si los 10 s son del brazo o del pit completo.
2. **Adaptador, sesión y carrera virtual duplican al supervisor del curso**, que es quien valida pose,
   turno y tiempo. Nuestra app solo recibe `cambiar(pose, pieza_trae)`, y el contrato no tiene el
   campo `id` de los duplicados. Sirven como banco de pruebas y para el informe, no corren en la carrera.
3. **El inventario es lo más aprovechable**, pero falta ligarlo a posiciones físicas: con 4 piezas B en
   E2, cada una está en otro lugar del almacén. Hoy `Geometria.almacen` tiene una posición por tipo.
   También hay que preguntar quién repone piezas con 5 equipos por tanda.

Cambio al copiarlo: el notebook se llamaba `JetCobot_GranPrix_Virtual.ipynb.ipynb`.
