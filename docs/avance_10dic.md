# Avance del 10 de diciembre: la vuelta completa con el carrito real

**Nivel 1 cumplido:** dos vueltas válidas seguidas con `banco` (brazos simulados), sin intervención:
103,9 s y 114,2 s. Las 9 paradas quedaron a <= 2,1 cm de la cruz según la cámara.

## Lo que se encontró y se cambió

| Hallazgo | Evidencia | Cambio |
|---|---|---|
| La odometría contaba un 21 % de más al girar | 355,4° de `/odom_eq05` contra 293° medidos en 4 giros | `b_eff` 0,2106 -> 0,2555 en `config/ruedas.yaml` (solo del equipo, no toca RC-0) |
| La odometría no da un rumbo fiable al corregir en marcha | Creyó volver de 12° a 0° y quedó ~14° desviado: terminó a 40 cm de E2 | **Apuntar al tag** (`apuntar: true`): gira con `/odom`, centra el tag a pulsos, avanza hacia él y para a 40 cm |
| El acople polar se pasaba | Giró 54° de más y perdió el tag | Ya no se usa; si se pierde el tag, se busca girando |
| La corrección de rumbo por tramo salía al revés | La iteración divergía con el tag a más distancia que lo recorrido | Bisección (`logica_piloto.py`) |
| Un "tag 1" a 2 m movía la pose | Pose a 228 cm | Se ignoran los tags a más de 0,8 m de la cruz al acoplar |
| En E1 se veía también un tag 4 | Se perdían lecturas del 1 | `vision_tag` publica la medición de cada tag visible |
| La pista parece de 1,5 m entre cruces | Tag 2 a 1,9 m de E1 | `lado: 1.5` (falta confirmarlo con cinta) |
| `vueltas:=` y `broker:=` no hacían nada | Con `vueltas:=1` siguió de largo | Se quitaron de `carrito.yaml`: la sección de un nodo manda sobre el launch |
| `liberar_eq05.sh` decía "detenidos" sin encontrarlos | `/cmd_vel` seguía con 2 publicadores | Busca los nodos sin la ruta |

Simulado con un carrito así: de 0/40 a 40/40 vueltas válidas. 159 pruebas.

## Límites

- El carrito informa `dth = 0`: la cámara no mide su giro con el tag de 6 cm. Se supone que quien
  mira al tag está de frente.
- El freno por caída del broker sigue sin probarse en el carrito.

## Red del nivel 3 en adelante

Broker, Race Control y estaciones simuladas en la laptop (Wi-Fi del carrito). La PC del lab (cable a
los brazos y Wi-Fi del carrito) corre `herramientas/puente_pc.py`; para los brazos, el broker es la IP
de esa PC en la red del lab.
