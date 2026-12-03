# GranPrix CapyTown — traspaso del carrito V2.4

**Fecha de corte:** 1 de diciembre de 2026. **Alcance:** terminar el carrito en simulación antes de integrar JetCobot. Este paquete de guías acompaña a `GranPrix_CapyTown_Avance_V24.zip`; no lo reemplaza ni modifica su código.

## Orden de lectura

1. [01_CONTEXTO_Y_ESTADO.md](01_CONTEXTO_Y_ESTADO.md): arquitectura, resultados, módulos y límites.
2. [02_INSTALACION_DESDE_CERO.md](02_INSTALACION_DESDE_CERO.md): Windows, Ubuntu, ROS, reconstrucción del simulador, Python y librerías.
3. [03_TERMINALES_SIMULACION_V24.md](03_TERMINALES_SIMULACION_V24.md): ejecutar lo que ya existe, con cinco terminales de trabajo y una ejecución separada del laboratorio MQTT.
4. [04_RACE_CONTROL_Y_MQTT.md](04_RACE_CONTROL_Y_MQTT.md): instalar y probar el juez oficial, tres terminales como mínimo (cuatro si se monitoriza MQTT simultáneamente).
5. [05_PLAN_V25_HASTA_JETCOBOT.md](05_PLAN_V25_HASTA_JETCOBOT.md): tareas de implementación, contrato, pruebas y criterios de entrega.
6. [06_CHECKLIST_Y_TRASPASO.md](06_CHECKLIST_Y_TRASPASO.md): checklist, registro de cambios y cómo compartir avances.

## Reglas para el equipo

- Todo se ejecuta inicialmente sin hardware conectado. No probar E-STOP o pérdida de red con motores físicos hasta validar el sistema y contar con supervisión.
- Conservar V2.4 y las evidencias; crear una rama/copia V2.5. No reemplazar los módulos de navegación sin justificación y pruebas de regresión.
- Python 3.10 para ROS 2 Humble; Python 3.12 separado para `pc-race`. No cambiar `/usr/bin/python3`.
- No confundir tres demostraciones: V2.4 con ROS (intercambios internos), laboratorio MQTT (tres clientes ficticios) y simulador del juez (mensajes sintéticos). Ninguna equivale por sí sola a una carrera integral.
- Los comandos etiquetados **existentes** corresponden a archivos del ZIP inspeccionado. Los comandos etiquetados **objetivo futuro** dependen de código aún no implementado; no ejecutarlos esperando que funcionen.
- En Windows, abrir una pestaña PowerShell normal por terminal y ejecutar `wsl -d Ubuntu-22.04`. Solo la instalación inicial de WSL podría requerir administrador. Los comandos Linux siguientes van dentro de Ubuntu.
- Usar el mismo `ROS_DOMAIN_ID` en todas las terminales ROS. Para pruebas locales se propone 0; si el equipo usa otro, cambiarlo en todas. El identificador MQTT de laboratorio es 1 (eq01), no el número oficial del equipo.

## Estado de verificación de estas guías

Se inspeccionaron los 933 elementos del ZIP del usuario, los archivos fuente, los CSV originales y los documentos de arquitectura del curso. Se volvieron a ejecutar 182 pruebas unitarias del carrito en un entorno de análisis sin ROS (Python 3.13.5, OpenCV 4.13.0, NumPy 2.3.5): todas pasaron. El ZIP contiene además el diagnóstico de Ubuntu con 182 pruebas OK. No se ejecutó RViz, ROS 2, la instalación de WSL ni el broker/Race Control desde este entorno; los pasos correspondientes deben comprobarse en la PC del compañero. No se certifica una carrera física ni cumplimiento oficial completo.


## Actualización de traspaso — 2026-12-02

Actualización V2.5: ejecutar únicamente el laboratorio lógico aislado descrito en `ENTREGA_V25.md`. Los resultados de navegación, MQTT y juez originales corresponden a sesiones diferentes. No se declara cierre oficial.
