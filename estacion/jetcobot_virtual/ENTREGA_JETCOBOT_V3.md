# JetCobot GranPrix EQ05 - V3 Virtual

Autor del aporte: Diego
Fecha: 07/12/2026

## Objetivo

Complementar el laboratorio JetCobot V2 mediante
herramientas de validacion visual y matematica offline.

## Desarrollo V3

- Deteccion de AprilTag 36h11.
- Identificacion provisional de piezas A/B/C.
- Rechazo de identificadores desconocidos.
- Reconocimiento de imagenes sin marcadores.
- Evaluacion de ruido, rotacion e iluminacion.
- Evaluacion ante desenfoque.
- Consistencia de identidad en secuencias.
- Validacion matematica de matrices.
- Auditoria visual de inventarios sinteticos.
- Visualizacion de resultados en JupyterLab.

## Resultados

| Evaluacion | Resultado |
|---|---|
| Reconocimiento inicial | 5/5 |
| Robustez visual | 24/24 |
| Consistencia de identidad | 9/9 |
| Validacion matematica | 6/6 |
| Auditoria de inventarios | 15/15 |
| Total de casos sinteticos | 59/59 |
| Pruebas automatizadas | 67/67 |

Tiempo de ejecucion de pytest: 1.64 segundos.

## Distribucion de pruebas

- 16 pruebas originales del repositorio.
- 31 pruebas incorporadas en V2.
- 20 pruebas nuevas de V3.
- Total: 67 pruebas aprobadas.

Los 59 casos sinteticos y las 67 pruebas
automatizadas presentan solapamiento.

## Reproduccion

Desde el directorio raiz del entregable:

    PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests vision_offline/pruebas -q

## Alcance

El desarrollo es exclusivamente offline.
No controla actuadores ni robots fisicos.
No sustituye al supervisor oficial.
No modifica la estrategia original del brazo.

## Limitaciones

- Calibracion experimental no verificada.
- Correspondencia de AprilTags provisional.
- Imagenes de evaluacion sinteticas.
- Inventarios utilizados en auditoria visual estaticos.
- Sin integracion visual en tiempo real.
- Cumplimiento temporal del brazo pendiente.
- Validacion fisica pendiente.

La V3 complementa el trabajo de calibracion de Sergio,
pero no sustituye ni certifica sus resultados.
