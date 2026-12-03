# 06 — Checklist de entrega y coordinación

## Lo que ya está validado

- [x] V2.4 y 182 pruebas unitarias OK (diagnóstico de Ubuntu y repetición de análisis).
- [x] Cuatro vueltas, 16 intercambios lógicos con ruido bajo (`vision_low_08`).
- [x] Cuatro vueltas, 16 intercambios lógicos con ruido medio (`vision_medium_02`).
- [x] AprilTags virtuales, corrección lateral, IMU, acople y recalibración.
- [x] Monitor de telemetría ROS, dashboard de demo y laboratorio MQTT independiente.

## El compañero debe completar (carrito)

- [ ] Extraer ZIP, reconstruir simulador, reproducir 182 pruebas y una tanda.
- [ ] Crear entorno Python 3.12, instalar y probar Race Control con broker local.
- [ ] Guardar resultado del juez, fijar contrato y confirmar plantilla oficial.
- [ ] Crear puente MQTT compatible Python 3.10 / contrato v1.
- [ ] Separar estaciones virtuales del controlador, sin JetCobot real.
- [ ] Confirmar cambios A/B/C, resultados y cierres de vuelta en juez.
- [ ] Integrar permiso, bandera roja, fin, pérdida de red y E-STOP.
- [ ] Verificar `twist_mux` y fallo seguro sin bypass.
- [ ] Unificar dashboard conectado a carrera real.
- [ ] Completar CSV y timestamps; videos por vuelta y rosbag2.
- [ ] Crear lanzador general y documentar CLI real.
- [ ] Ejecutar pruebas integradas nominales y de fallo; guardar evidencias.
- [ ] Entregar interface y documentación de estaciones para JetCobot.

## Copia de seguridad antes de cambiar código (Terminal 2)

```bash
cd ~/robotica
cp -a capytown_final "capytown_final_respaldo_$(date +%Y%m%d_%H%M%S)"
cd capytown_final
```

La copia incluye el venv y es solo respaldo local; no trasladarlo a otro equipo. En un repo Git ya configurado, usar `git status`, `git switch -c carrito-v25` (si la rama aún no existe); no ejecutar `git init` encima de otro repo sin revisar su organización. Mantener código del curso separado y seguir política de fork/submódulo de la entrega oficial. No subir evidencias grandes/credenciales al repo sin revisar.

## Diagnóstico para compartir (Terminal 2)

```bash
cd ~/robotica/capytown_final
source /opt/ros/humble/setup.bash
source ~/robotica/microrospi5pc/yahboomcar_ws/install/setup.bash
source .venv/bin/activate
{
  echo '===== UBUNTU/PYTHON/ROS ====='
  lsb_release -a
  python --version
  echo "$ROS_DISTRO"
  echo '===== MODULOS ====='
  find carrito estacion web pruebas -type f -name '*.py' | sort
  echo '===== CONTROLADOR ====='
  python -m carrito.tanda_vision --help
  echo '===== SIMULADOR ====='
  ros2 pkg prefix yahboomcar_sim
  echo '===== PRUEBAS ====='
  python -m unittest discover -s pruebas -v
  echo '===== MEDIUM HISTORICO ====='
  cat evidencias/vision_medium_02/resumen.json
} > "diagnostico_$(date +%Y%m%d_%H%M%S).txt" 2>&1
ls -lt diagnostico* | head
explorer.exe .
```

Compartir el diagnóstico y evidencia nueva, no reemplazar las carpetas anteriores. No incluir secretos en logs. Para Race Control ejecutar pytest en T8, no en el venv ROS.

## Registro de cambios (rellenar después de cada tarea)

| Fecha | Responsable | Fase | Archivos modificados | Pruebas / evidencia | Resultado / bloqueo |
|---|---|---|---|---|---|
| 2026-12-01 | Equipo | V2.4 | Base entregada | vision_medium_02, diagnóstico 182 OK | Navegación validada; integración pendiente |
| | | | | | |

## Empaquetar avance actualizado (Terminal 2, con procesos detenidos)

```bash
cd ~
mkdir -p /mnt/c/ROBOTICA
ARCHIVO="/mnt/c/ROBOTICA/GranPrix_CapyTown_Avance_$(date +%Y%m%d_%H%M%S).zip"
zip -r -y "$ARCHIVO" robotica \
  -x '*/.venv/*' '*/.venv-race/*' '*/__pycache__/*' '*/.pytest_cache/*' \
     '*/yahboomcar_ws/build/*' '*/yahboomcar_ws/install/*' '*/yahboomcar_ws/log/*' \
     'robotica/capytown_final_respaldo_*/*' '*/.git/*' '*/.env' '*/.env.*' \
     '*/passwd' '*/passwords' '*/laboratorio_mqtt/ledger_*.sqlite3*'
unzip -t "$ARCHIVO" | tail -1
ls -lh "$ARCHIVO"
explorer.exe C:\\ROBOTICA
```

Este comando crea un ZIP nuevo y evita entornos no portables. Las exclusiones no garantizan que no haya credenciales: revisar el contenido antes de compartir. Si se necesita conservar un ledger de prueba, exportarlo y compartirlo aparte tras revisión. Excluir `.git` es una decisión para ZIP de traspaso, no sustituye el historial del repositorio oficial.

## Entrega a quien desarrolla JetCobot

Compartir los siete MD, ZIP de código, resultados de prueba y contrato v1. Acordar número de equipo, coordenadas/frames oficiales, nombres de estaciones, estados, permisos, criterios de rechazo y plazos. El brazo debe operar como estación externa y no como parte interna del controlador. No se requiere desarrollar MoveIt 2 para cerrar la prueba del carrito con estaciones virtuales; la validación de cinemática, pinza y guardian de JetCobot viene después.


## Actualización de traspaso — 2026-12-02

Checklist actualizado: instalación y reproducción V2.4, juez independiente, estaciones lógicas separadas y dashboard informativo realizados; puente externo, seguridad conjunta, 4 vueltas aceptadas en una misma tanda, cinco CSV contemporáneos, MP4 de cámara, bag integral, launch ROS y validación oficial pendientes. No se requiere MoveIt para este cierre. Se conserva el contrato de estación, pendiente de acordar con el profesor.
