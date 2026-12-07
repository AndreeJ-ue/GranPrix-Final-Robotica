# Viernes 4: preparar el carrito y probarlo

Último día de laboratorio. Esta guía agrega lo que encontró Simón en la mañana
([revisión](revision_avance_simon_20261204.md)) y después sigue con
[jueves_carrito.md](jueves_carrito.md) desde la sección 3.

**Ruedas levantadas hasta el paso 5.** Alguien siempre listo para levantar el carrito.

## 1. Hora de la Pi (2 min)

La Pi marcaba julio de 2026. Race Control compara los `ts` del carrito con los de las estaciones
para validar cada vuelta, así que la hora tiene que ser la real. En PowerShell (pide la contraseña
de `pi` y la de `sudo`):

```powershell
ssh -t pi@10.42.0.1 "sudo date -u -s @$([DateTimeOffset]::UtcNow.ToUnixTimeSeconds())"
```

El contenedor `ros2_dev` usa el mismo reloj. Al reiniciar la Pi sin internet vuelve a desfasarse:
repetir este paso.

## 2. Instalar nuestro paquete (5 min)

La copia que hay en el carrito es vieja. En la carpeta del repo:

```powershell
py carrito/scripts/armar_paquete.py
```

```powershell
scp $HOME\Downloads\eq05_carrito.tar.gz pi@10.42.0.1:/home/pi/
```

```powershell
ssh pi@10.42.0.1 'tar xzf eq05_carrito.tar.gz && bash eq05_carrito/instalar_eq05.sh'
```

Debe terminar con **`108 passed`**.

## 3. Liberar la cámara y `/cmd_vel` (2 min)

Al encender, `capytown-stack.service` lanza `camara_node`, `tag_dock_node`, `tablero_node` y
`pit_real_node`: toman `/dev/video0` y publican en `/cmd_vel`. El script detiene **solo esos
cuatro**. No toca el bringup, micro-ROS, el ESP32 ni el servicio. Tras un reinicio vuelven, así
que hay que repetir este paso.

```powershell
ssh pi@10.42.0.1 'bash /home/pi/yahboomcar_ws/eq05/liberar_eq05.sh'
```

Tiene que mostrar:
- `OK: detenidos`
- `/cmd_vel`: `Publisher count: 0`
- cámara: `OK: libre`
- `/odom`: si ya tiene **1 publicador**, el servicio dejó corriendo un bringup: **no lanzar
  otro**. Si `/odom` no existe, lanzar el bringup como en jueves_carrito.md, sección 2.

Para solo revisar, sin detener nada: `liberar_eq05.sh --solo-ver`.

## 4. Verificar (2 min)

En el contenedor, como en jueves_carrito.md, sección 2:

```bash
bash /root/yahboomcar_ws/eq05/verificar_eq05.sh
```

Mirar que `/cmd_vel` tenga 0 publicadores, que `/odom` tenga 1 y que la hora sea la de la laptop.

## 5. Seguir con jueves_carrito.md desde la sección 3

Escalas e IMU con `prueba_tramo`, visión y primer tramo con `banco.launch.py`.

## Vigilante: cómo reanuda (decisión del 4 dic)

| Qué pasa | El vigilante frena | Cómo sigue |
|---|---|---|
| Bandera roja | Sí | **Solo**, al volver la verde. Es lo que espera el reto, y no cuenta como intervención |
| Se pierde el enlace con el broker (o el puente calla 1,5 s) | Sí | Queda **enclavado** (`enlace_perdido`) aunque el broker vuelva. Hace falta `reanudar`, que es intervención |
| E-STOP | Sí | Enclavado hasta `reanudar` |
| El piloto deja de mandar 0,3 s | Sí | Solo, en cuanto vuelve a mandar |

Con el `banco`, el enlace siempre está bien (`/granprix/enlace` = true), así que no se enclava.
Para reanudar a mano:

```bash
ros2 topic pub --once /granprix/orden std_msgs/String "{data: reanudar}"
```

## Tablero de pits (sección 8 del reto)

- **Con el `banco`:** `banco.launch.py` ya lanza `puente_web` sin MQTT. Abrir `http://10.42.0.1:8080`
  desde la laptop conectada al wifi del carrito. Sin tablero: `tablero:=false`.
- **En la carrera:** `puente_web` normal (con broker) sirve el mismo tablero en `:8080`.
- **Sin carrito, en la laptop:** `py herramientas/tablero_demo.py` → `http://127.0.0.1:8080`. Corre el piloto
  real contra el mundo simulado; sirve para ensayar la defensa.

Bloques: Control (Iniciar con cuenta 3-2-1 solo con turno, Reset carrito, Reiniciar vuelta, E-STOP),
Cronometraje (vuelta n/4, última, mejor, delta, sectores con colores F1), Estaciones (estado, tiempo de
pit, error antes → después), Carrito (video, pieza, escalas, v, ω, batería, latencia), Banderas
(verde, amarilla, roja, cuadros) e Intervenciones (contador y bitácora). Además: mapa con la pose y
salud del sistema.
