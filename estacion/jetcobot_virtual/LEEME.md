# JetCobot virtual (Diego): V2 del 4 dic y V3 del 7 dic 2026

Avance de Diego sobre nuestra `estacion/app_equipo`, copiado tal cual de sus ZIP
`JetCobot_GranPrix_EQ05_V2_Virtual.zip` y `..._V3_Virtual.zip`. Sus explicaciones están en
[ENTREGA_JETCOBOT.md](ENTREGA_JETCOBOT.md) (V2) y [ENTREGA_JETCOBOT_V3.md](ENTREGA_JETCOBOT_V3.md) (V3).
Todo es simulación offline: no usa el brazo, la cámara, MQTT ni ROS.

```
cd estacion/jetcobot_virtual
python -m pytest tests vision_offline/pruebas      # 67 pruebas (47 de V2 + 20 de V3)
```

La V3 solo **agrega** `vision_offline/`, el notebook `JetCobot_Vision_Validacion_Offline.ipynb` y su
nota de entrega; los archivos de la V2 no cambiaron. Requiere `opencv-contrib-python`
(`vision_offline/requirements.txt`).

## Qué trae

- Inventarios A/B/C por estación (`app_equipo/inventario_virtual.py`).
- Adaptador, sesión y carrera virtual con duplicados, errores y límite de tiempo
  (`adaptador_offline.py`, `sesion_offline.py`, `carrera_virtual.py`).
- Reproducción de las 16 poses de la carrera simulada de Simón (`evidencias/capytown/`).
- Notebook con los gráficos de inventario por vuelta (`JetCobot_GranPrix_Virtual.ipynb`).
- **V3, `vision_offline/`:** detección de AprilTag 36h11 en imágenes sintéticas, robustez ante ruido,
  rotación de 25°, baja iluminación y desenfoque (24/24), consistencia de identidad en secuencias,
  validación de que una matriz 4×4 sea una transformación rígida, y auditoría visual de inventarios.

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

4. **V3: todo se prueba con imágenes sintéticas** (tag generado por OpenCV, fondo blanco, 160 px).
   No reemplaza probar con la cámara real del brazo, y la correspondencia tag → pieza
   (`{1: A, 2: B, 3: C}`) es provisional.
5. **V3: `validar_matriz` comprueba la forma de la matriz, no su precisión.** La `T_base_cam` de la
   calibración del 4 dic pasa esa prueba (es una rotación válida) aunque su error medio fue 23,5 mm.
   La precisión solo se mide con el error por punto de `estacion/lab_brazo`.

Cambios al copiarlo: el notebook de la V2 se llamaba `JetCobot_GranPrix_Virtual.ipynb.ipynb`, y la
carpeta pasó de `jetcobot_v2_virtual` a `jetcobot_virtual`.
 el notebook se llamaba `JetCobot_GranPrix_Virtual.ipynb.ipynb`.
