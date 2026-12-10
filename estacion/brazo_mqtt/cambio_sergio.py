"""Une el código del brazo de Sergio (7 dic) con estacion_brazo.py: arma `cambio(pieza_trae, pose)`.

El notebook de Sergio ya hace el cambio completo cuando VE un cubo en el carrito:
  recoger_cubo (cámara -> T_BASE_CAM -> coords) -> ANGULOS_DEJAR (suelta) -> ANGULOS_ALMACEN (toma
  otro) -> vuelve a las coordenadas donde recogió -> suelta.
Pero lo disparaba la detección de movimiento. Aquí lo dispara la SOLICITUD del carrito, y se separa
en los tres casos del reto:

  pieza_trae   estación   qué hace el brazo
  None         E1         toma una pieza del ALMACÉN y la deja en la CUNA del carrito
  "A" / "B"    E2 / E3    toma la pieza de la cuna (con la cámara), la deja a un costado y pone otra
  "C"          E4         toma la pieza de la cuna (con la cámara) y la deja a un costado

E1 es el único caso sin cubo en la cuna, así que la cámara no tiene qué ver: usa las coordenadas de
la cuna guardadas con `registrar_cuna()` (carrito parado en la cruz con un cubo en la cuna). Esas
coordenadas NO se corrigen con la pose del carrito: el carrito solo pide el cambio si está a
<= 2,4 cm y 3,6° de la cruz. Si eso no alcanza para la garra, hay que agregar la corrección.

En el notebook, después de las celdas de Sergio (mc, cap, funciones):

    import sys; sys.path.insert(0, "/home/jetson/eq05")
    from cambio_sergio import crear_cambio, registrar_cuna
    registrar_cuna(globals(), n=1)          # una vez por estación: carrito en la cruz, cubo en la cuna
    cambio = crear_cambio(globals(), n=1)
    cambio(None, (0, 0, 0))                 # prueba en seco de E1 SIN carrito moviéndose

`g` es el diccionario de globales del notebook: así se usan las funciones y constantes de Sergio sin
copiarlas (si él las cambia, esto usa las nuevas).
"""
import json
import os
import time

ARCHIVO_CUNA = "cuna_estacion{n}.json"


class ErrorBrazo(RuntimeError):
    """La estación responde ok=False y el carrito reintenta (o el humano interviene)."""


def _necesita(g, *nombres):
    faltan = [n for n in nombres if n not in g]
    if faltan:
        raise ErrorBrazo(f"faltan en el notebook: {', '.join(faltan)} (¿se corrieron las celdas de Sergio?)")


def _ver_cubo(g, timeout=None):
    """Cámara del brazo -> objetivo de la garra (x, y, z, yaw) del cubo que está en la cuna."""
    _necesita(g, "mc", "cap", "ir_a_pose_monitoreo", "buscar_qr_estable", "localizar_cubo", "objetivo_garra")
    g["ir_a_pose_monitoreo"](g["mc"])
    r = g["buscar_qr_estable"](g["cap"], timeout or g.get("TIMEOUT_BUSQUEDA_QR", 5.0))
    if r is None:
        raise ErrorBrazo("la cámara del brazo no ve el tag del cubo en la cuna")
    loc = g["localizar_cubo"](r[1])
    obj = g["objetivo_garra"](loc) if loc else None
    if obj is None:
        raise ErrorBrazo("cubo fuera del rango de trabajo del brazo")
    return obj


def registrar_cuna(g, n):
    """Con el carrito en la cruz de la estación n y un cubo en la cuna: guarda dónde está la cuna."""
    x, y, z, yaw = _ver_cubo(g)
    datos = {"x": x, "y": y, "z": z, "yaw": yaw, "ts": time.time()}
    with open(ARCHIVO_CUNA.format(n=n), "w") as f:
        json.dump(datos, f)
    print(f"Cuna de E{n} guardada: {datos}")
    return datos


def _cuna(n):
    ruta = ARCHIVO_CUNA.format(n=n)
    if not os.path.exists(ruta):
        raise ErrorBrazo(f"no hay {ruta}: correr registrar_cuna(globals(), n={n}) con el carrito en la cruz")
    with open(ruta) as f:
        d = json.load(f)
    return d["x"], d["y"], d["z"], d["yaw"]


def crear_cambio(g, n):
    """Devuelve cambio(pieza_trae, pose) para estacion_brazo.Estacion."""
    _necesita(g, "mc", "GARRA_ABIERTA", "GARRA_CERRADA", "VEL_GARRA", "POSE_INICIAL", "ANGULOS_DEJAR",
              "ANGULOS_ALMACEN", "ir_a_angulos", "recoger_cubo", "ir_a_pose_monitoreo", "mover_coords",
              "ORIENTACION_GARRA", "Z_APROXIMACION_EXTRA")
    mc = g["mc"]

    def soltar():
        mc.set_gripper_value(g["GARRA_ABIERTA"], g["VEL_GARRA"])
        time.sleep(0.8)

    def cerrar():
        mc.set_gripper_value(g["GARRA_CERRADA"], g["VEL_GARRA"])
        time.sleep(0.8)

    def sacar_de_la_cuna():
        """Toma el cubo de la cuna (cámara) y lo deja a un costado. Devuelve dónde estaba."""
        try:
            obj = _ver_cubo(g)
        except ErrorBrazo:
            # sin cámara o sin ver el tag: la posición enseñada a mano, si la hay (arranque_brazo.py)
            if not os.path.exists(ARCHIVO_CUNA.format(n=n)):
                raise
            obj = _cuna(n)
        if not g["recoger_cubo"](mc, obj):
            soltar()
            g["ir_a_pose_monitoreo"](mc)
            raise ErrorBrazo("la garra cerró vacía al tomar de la cuna")
        donde = list(g.get("COORDENADAS_RECOGIDA") or [])
        g["ir_a_angulos"](mc, g["POSE_INICIAL"])
        g["ir_a_angulos"](mc, g["ANGULOS_DEJAR"])
        soltar()
        g["ir_a_angulos"](mc, g["POSE_INICIAL"])
        return donde

    def poner_en(coords):
        """Toma una pieza del almacén y la deja en `coords` (x, y, z, rx, ry, rz) de la cuna."""
        g["ir_a_angulos"](mc, g["ANGULOS_ALMACEN"])
        cerrar()
        g["ir_a_angulos"](mc, g["POSE_INICIAL"])
        x, y, z, rx, ry, rz = coords
        g["mover_coords"](mc, [x, y, z + g["Z_APROXIMACION_EXTRA"], rx, ry, rz], modo=0)
        g["mover_coords"](mc, [x, y, z, rx, ry, rz], modo=1)
        soltar()
        g["mover_coords"](mc, [x, y, z + g["Z_APROXIMACION_EXTRA"], rx, ry, rz], modo=1)

    def cambio(pieza_trae, pose):
        if pieza_trae is None:                                   # E1: solo dejar
            x, y, z, _yaw = _cuna(n)
            rx, ry, rz = g["ORIENTACION_GARRA"]
            poner_en([x, y, z, rx, ry, rz])
        elif pieza_trae in ("A", "B"):                           # E2 / E3: cambiar
            donde = sacar_de_la_cuna()
            if len(donde) != 6:
                raise ErrorBrazo("no quedaron guardadas las coordenadas de recogida")
            poner_en(donde)
        elif pieza_trae == "C":                                  # E4: solo retirar
            sacar_de_la_cuna()
        else:
            raise ErrorBrazo(f"pieza_trae desconocida: {pieza_trae!r}")
        g["ir_a_pose_monitoreo"](mc)                             # fuera del camino del carrito
    return cambio
