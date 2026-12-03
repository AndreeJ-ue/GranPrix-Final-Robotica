# CapyTown V2.5 — entrega de laboratorio, no certificada

## Ejecución nueva
Desde `robotica/capytown_final`, con hardware desconectado:
```bash
python -m carrito.tanda_integrada
```
IPC: cuatro estaciones en procesos separados, reproduce magnitudes históricas de 16 pits.
Variante de comunicaciones (no ejecutada en el entorno de empaquetado):
```bash
python -m carrito.tanda_integrada --mqtt-laboratorio
```
Requiere Paho 2.x y Mosquitto local 18883. Usa exclusivamente un namespace
`laboratorio/v25/<uuid>`, nunca el contrato de carrera en vivo. Cada solicitud
tiene un tópico propio de laboratorio. Las autorizaciones internas son ficticias.
No iniciar ROS, ni conectar hardware, ni usarlo como controlador físico.
El programa falla ante respuesta incompatible, ausencia de respuesta o error histórico.
Los plazos IPC/MQTT no certifican el watchdog de 1.5 s ni parada física.

## Evidencias
- `evidencias/reproduccion_entrega_ipc`: ejecución nueva (16/16, 4 ciclos lógicos).
  CSV de pits, mensajes (IPC), ciclos y eventos de fallo; no incluye sensores nuevos.
- `evidencias/tanda_v25_20261201_173621`: navegación histórica ROS, 4 vueltas.
- `evidencias/fase24/sesion_integrada_20261202_060359`: sesión MQTT histórica.
- `evidencias/fase23`: mensajes de juez independiente.
- `evidencias/fase27`: evidencias históricas y bag preliminar.
Los tiempos de reproducción son de proceso, no tiempos oficiales de carrera.
El CSV histórico de pits no tiene componentes de pose con signo; se emplean
magnitudes equivalentes, no se reconstruye la pose original.

## Contrato de estación para coordinación JetCobot
E1 vacío→A, E2 A→B, E3 B→C, E4 C→vacío. El contrato oficial v1 está en
`../GranPrix-main/GranPrix-main/docs/arquitectura/00-contrato-mqtt.md`.
Los modelos virtuales no son implementaciones físicas. Acordar con el profesor
frames, autorización, correlación de resultados y reglas de despliegue.
No usar el supervisor ficticio en red oficial.

## Pendientes obligatorios
- Plantilla, guardián, mux, dock frames y reglas oficiales de turno.
- Puente ROS de carrera y seguridad conjunta, sin rutas de bypass.
- Tanda simultánea ROS/MQTT/juez, cuatro vueltas válidas y 16 pits.
- Fallos integrados, pérdida silenciosa y medidas de parada.
- Dashboard con datos de la tanda conjunta, cinco CSV contemporáneos,
  MP4 de cámara por vuelta y bag completo, launch ROS empaquetado.
- Regresión total en WSL y aceptación del profesor.

No se modificó el controlador de navegación ni el juez. La suite completa
no se ejecutó en el entorno de empaquetado (Python 3.13, sin ROS/Paho).
Las guías originales se conservan con una adenda de estado en `guias_v25`.
El ZIP excluye caches, entornos y el ledger SQLite activo; revisar credenciales
antes de redistribuir. El código legado del curso se conserva como referencia,
no ejecutar con hardware.
