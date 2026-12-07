# JetCobot GranPrix - Equipo 05

## Alcance
Desarrollo y validacion exclusivamente virtual.
Sin conexiones al hardware ni al supervisor oficial.

## Resultados
- 35/35 pruebas automatizadas aprobadas.
- 16 pruebas originales conservadas.
- 19 nuevas pruebas automatizadas.
- Cuatro estaciones virtuales E1-E4.
- Cuatro ciclos y 16 intercambios logicos.
- Inventarios A/B/C y control de duplicados.
- 7/7 controles de aceptacion logica.
- 16/16 solicitudes historicas CapyTown aceptadas.
- Cero rechazos en la reproduccion historica.

## Modulos nuevos
- app_equipo/inventario_virtual.py
- app_equipo/adaptador_offline.py
- tests/test_inventario_virtual.py
- tests/test_adaptador_offline.py

## Rendimiento modelado
- E1: maximo 11.850 s.
- E2: maximo 20.165 s.
- E3: maximo 20.165 s.
- E4: maximo 9.540 s.
- Total modelado: 228.886 s.
- Dentro de 10 s: 5/16.

Los tiempos son estimaciones matematicas.
No representan mediciones fisicas.

## Ejecutar pruebas offline
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests -v

## Pendientes
- Cumplimiento del presupuesto temporal del pit.
- Compatibilidad con la plantilla oficial.
- Integracion conjunta en tiempo real.
- Validacion de fallos conjuntos.
- Revision de seguridad por el profesor.
- Validacion fisica supervisada.

La reproduccion historica no equivale a una
carrera conjunta aceptada por Race Control.

## Actualizacion 04-12-2026

- 47 pruebas automatizadas aprobadas.
- 31 pruebas nuevas respecto al repositorio original.
- 20/20 casos de validacion logica del adaptador.
- Cuatro procesos concurrentes.
- Visualizacion de inventarios por ciclo.
- 16/16 casos de estrategia con poses historicas.
- Componente secuencial CarreraVirtual.
- Integracion directa con BrazoSimulado.
- Interrupcion correcta ante exceso temporal.

## Nuevos ejecutores

- ejecutar_laboratorio.py
- evaluar_fase4.py
- laboratorio_estaciones.py
- laboratorio_simultaneo.py
- integrar_estrategia_virtual.py

## Limitaciones pendientes

La integracion directa se interrumpe en E2:
E1: 9.646 segundos.
E2: 20.596 segundos.

No se acredita cumplimiento temporal del pit.
No existe validacion fisica.
No existe integracion ROS conjunta con Race Control.
La compatibilidad definitiva depende del supervisor oficial.

Todo el desarrollo corresponde a software offline.
