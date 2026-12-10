"""Código del brazo de Sergio (7 dic), como módulo: configuración y funciones, sin abrir el brazo.

Sale de estacion/lab_brazo/sergio_0712_notebook.txt sin cambios de lógica. Lo usa arranque_brazo.py.
"""
### ===================== CELDA 0a · CONFIGURACIÓN =====================
import os, time, threading
import numpy as np
import cv2
from pymycobot.mycobot import MyCobot
import ipywidgets as widgets
from IPython.display import display


# nuevo =============
R_VERTICAL = 170         # mm: hasta aquí la garra va vertical (ajústalo)
R_INCLINADO_MAX = 230    # mm: a esta distancia se aplica la inclinación máxima
INCLINACION_MAX = 15     # grados
SIGNO_INCLINACION = -1   # tu prueba: ry negativo aleja la garra de la base

def orientacion_para(x, y, yaw):
    rx, ry, rz = ORIENTACION_GARRA
    r = float(np.hypot(x, y))
    if r > R_VERTICAL:
        f = min(1.0, (r - R_VERTICAL) / (R_INCLINADO_MAX - R_VERTICAL))
        ry = ry + SIGNO_INCLINACION * INCLINACION_MAX * f
    if USAR_YAW_CUBO:
        rz = rz + yaw
    return rx, ry, (rz + 180) % 360 - 180
# nuevo =============


PUERTO_SERIAL = "/dev/ttyUSB0"     # Jetson: /dev/ttyTHS1 | por USB: /dev/ttyUSB0
BAUDIOS = 1000000
CAMARA_ID = 0
ANCHO, ALTO = 640, 480

POSE_INICIAL = [0, 0, 0, 0, 0, -45]
ANGULOS_DEJAR =  [120, -39, -73, 19, 0, -45]   # COORD_DESPACHO
# ANGULOS_ALMACEN  = [-82, -45, -57, 0, 0, -45]   #  COORDS_ALMACEN
ANGULOS_ALMACEN  = [-84, -45, -57, 5, 0, -45]

ARCHIVO_T = "T_base_cam.npy"       # cámara -> base del brazo (paso 2)

_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
_aruco = cv2.aruco.ArucoDetector(_dict, cv2.aruco.DetectorParameters())


VEL_MOV = 40
VEL_MOV_FAST = 50
VEL_GARRA = 100


# Detección de movimiento
AREA_MIN_MOVIMIENTO = 1500
UMBRAL_DIFF = 25
FRAMES_QR_ESTABLE = 15
TOL_ESTABLE_PX = 6
TIMEOUT_BUSQUEDA_QR = 5.0

# Geometría del objeto: medir con regla el CUADRADO NEGRO del tag impreso
QR_LADO_MM = 22.0
CUBO_LADO_MM = 30.0

# Agarre
ORIENTACION_GARRA = [-178.0, 0.0, 0.0]
USAR_YAW_CUBO = False
Z_APROXIMACION_EXTRA = 60.0
Z_MINIMO_SEGURO = 60.0
OFFSET_Z_AGARRE = 0.0
Z_LEVANTAR_EXTRA = 80.0
GARRA_ABIERTA = 100
GARRA_CERRADA = 0
GARRA_MIN_CON_OBJETO = 8
X_RANGO = (80, 280)
Y_RANGO = (-250, 250)

# Cámara (los mismos valores de Sergio)
CAMERA_MATRIX = np.array([
    [600.0, 0.0, 320.0],
    [0.0, 600.0, 240.0],
    [0.0, 0.0, 1.0]],dtype=np.float64)

DIST_COEFFS = np.zeros((5, 1), dtype=np.float64)

POSE_MONITOREO = [0, 20, 10, -80, 0, -45]   # grados; si se cambia, hay que recalibrar el paso 2
T_BASE_CAM = np.array([
    [-3.42324355e-02, -9.57163611e-01,  2.87516889e-01,
         1.25629916e+02],
       [-9.99351833e-01,  3.59893356e-02,  8.25813366e-04,
        -6.05691303e+01],
       [-1.11379803e-02, -2.87302260e-01, -9.57775212e-01,
         4.17044679e+02],
       [ 0.00000000e+00,  0.00000000e+00,  0.00000000e+00,
         1.00000000e+00]
], dtype=np.float64)
OFFSET_PICK = np.array([38.0, -8.0, 5.0])  # [dx, dy, dz] mm, ajuste manual


# POSE_MONITOREO = [0, 0, -10, -40, 0, -45]
# T_BASE_CAM = np.array([
#     [ 1.46296522e-03, -9.93973273e-01, -1.09612916e-01,
#          2.52183378e+02],
#        [-9.87977928e-01, -1.83815556e-02,  1.53498313e-01,
#         -6.33924697e+01],
#        [-1.54588077e-01,  1.08070579e-01, -9.82050547e-01,
#          4.07386207e+02],
#        [ 0.00000000e+00,  0.00000000e+00,  0.00000000e+00,
#          1.00000000e+00]
# ], dtype=np.float64)
# OFFSET_PICK = np.array([40.0, 0.0, 10.0])  # [dx, dy, dz] mm, ajuste manual


print(f"T_base_cam cargada de {ARCHIVO_T}" if T_BASE_CAM is not None else "Falta T_base_cam: hacer el paso 2.")
COORDENADAS_RECOGIDA = None


# ===================== CELDA 0b · FUNCIONES (de Sergio, sin cambios de lógica salvo lo marcado) =====================
class CamaraVivo:
    # Un hilo lee la cámara sin parar; el algoritmo y el visor comparten los frames.
    def __init__(self, cap):
        self.cap = cap
        self._cond = threading.Condition()
        self._frame, self._seq, self._seq_leido, self._run = None, 0, 0, True
        self._t = threading.Thread(target=self._loop, daemon=True)
        self._t.start()

    def _loop(self):
        while self._run:
            ok, f = self.cap.read()
            if not ok:
                time.sleep(0.01)
                continue
            with self._cond:
                self._frame = f
                self._seq += 1
                self._cond.notify_all()

    def read(self, timeout=2.0):
        with self._cond:
            self._cond.wait_for(lambda: self._seq > self._seq_leido, timeout)
            if self._frame is None or self._seq == self._seq_leido:
                return False, None
            self._seq_leido = self._seq
            return True, self._frame.copy()

    def ultimo_frame(self):
        with self._cond:
            return None if self._frame is None else self._frame.copy()

    def isOpened(self):
        return self.cap.isOpened()

    def release(self):
        self._run = False
        self._t.join(timeout=1.0)
        self.cap.release()


imgbox = widgets.Image(format='jpeg', width=640, height=480)
salida_visor = widgets.Output()


def ver_camara_en_vivo(cam, fps=15, dibujar_marcador=True):
    parar = threading.Event()

    def loop():
        while not parar.is_set():
            try:
                frame = cam.ultimo_frame()
                if frame is not None:
                    if dibujar_marcador:
                        r = detectar_qr(frame)
                        if r is not None:
                            texto, esq = r
                            cv2.polylines(frame, [esq.astype(np.int32).reshape(-1, 1, 2)], True, (0, 255, 0), 2)
                            cx, cy = esq.mean(axis=0).astype(int)
                            cv2.putText(frame, f"ID {texto}", (cx + 8, cy - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                    imgbox.value = cv2.imencode('.jpg', frame)[1].tobytes()
            except Exception as e:
                with salida_visor:
                    print("Error visor:", e)
                break
            time.sleep(1.0 / fps)

    threading.Thread(target=loop, daemon=True).start()
    return parar.set


def esperar_movimiento(mc, timeout=15.0):
    t0, ultimo = time.time(), None
    time.sleep(0.3)
    while time.time() - t0 < timeout:
        try:
            ultimo = mc.is_moving()
            if ultimo == 0:
                return True
        except Exception as e:
            ultimo = e
        time.sleep(0.1)
    # NUEVO: antes esperaba los 15 s en silencio. -1 o error = el brazo no responde por el serial
    print(f"[!] El brazo no confirmó que terminó de moverse en {timeout:.0f} s (is_moving -> {ultimo!r}).")
    return False


def ir_a_pose_monitoreo(mc):
    mc.send_angles(POSE_MONITOREO, VEL_MOV)
    esperar_movimiento(mc)


def mover_coords(mc, coords, modo=1):
    mc.send_coords(coords, VEL_MOV, modo)
    esperar_movimiento(mc)


def inicializar_robot():
    mc = MyCobot(PUERTO_SERIAL, BAUDIOS)
    mc.set_gripper_value(GARRA_ABIERTA, VEL_GARRA)
    ir_a_pose_monitoreo(mc)
    print("[F1] Robot inicializado y en pose de monitoreo.")
    return mc


def inicializar_camara():
    cap = cv2.VideoCapture(CAMARA_ID)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, ANCHO)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, ALTO)
    if not cap.isOpened():
        raise RuntimeError("No se pudo abrir la cámara (¿otro programa o kernel la tiene abierta?).")
    for _ in range(10):
        cap.read()
    print("[F1] Cámara inicializada.")
    return CamaraVivo(cap)


def preprocesar(frame):
    return cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (21, 21), 0)


def area_movimiento(gris_previo, gris_actual):
    diff = cv2.absdiff(gris_previo, gris_actual)
    _, th = cv2.threshold(diff, UMBRAL_DIFF, 255, cv2.THRESH_BINARY)
    th = cv2.dilate(th, None, iterations=2)
    contornos, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return max((cv2.contourArea(c) for c in contornos), default=0.0)


def hay_movimiento(gris_previo, gris_actual):
    return area_movimiento(gris_previo, gris_actual) > AREA_MIN_MOVIMIENTO


def detectar_qr(frame):
    # Devuelve (id_texto, esquinas 4x2) del tag más grande, o None.
    gris = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    esquinas, ids, _ = _aruco.detectMarkers(gris)
    if ids is None or len(ids) == 0:
        return None
    areas = [cv2.contourArea(c.reshape(4, 2).astype(np.float32)) for c in esquinas]
    i = int(np.argmax(areas))
    return str(int(np.ravel(ids)[i])), esquinas[i].reshape(4, 2).astype(np.float64)


def buscar_qr_estable(cap, timeout=TIMEOUT_BUSQUEDA_QR):
    t0, estables, centro_prev, ultimo = time.time(), 0, None, None
    while time.time() - t0 < timeout:
        ok, frame = cap.read()
        if not ok:
            continue
        r = detectar_qr(frame)
        if r is None:
            estables, centro_prev = 0, None
            continue
        texto, esquinas = r
        centro = esquinas.mean(axis=0)
        estables = estables + 1 if centro_prev is not None and np.linalg.norm(centro - centro_prev) < TOL_ESTABLE_PX else 1
        centro_prev, ultimo = centro, (texto, esquinas)
        if estables >= FRAMES_QR_ESTABLE:
            return ultimo
    return None


def pnp_tag(esquinas):
    h = QR_LADO_MM / 2.0
    obj = np.array([[-h, h, 0], [h, h, 0], [h, -h, 0], [-h, -h, 0]], dtype=np.float64)
    ok, rvec, tvec = cv2.solvePnP(obj, esquinas, CAMERA_MATRIX, DIST_COEFFS, flags=cv2.SOLVEPNP_IPPE_SQUARE)
    return (rvec, tvec) if ok else None


def localizar_cubo(esquinas):
    if T_BASE_CAM is None:                                   # NUEVO: aviso claro en vez de un error de numpy
        raise RuntimeError("Falta T_base_cam: corre primero el paso 2 (calibrar cámara -> base).")
    r = pnp_tag(esquinas)
    if r is None:
        return None
    rvec, tvec = r
    T_cam_qr = np.eye(4)
    T_cam_qr[:3, :3], _ = cv2.Rodrigues(rvec)
    T_cam_qr[:3, 3] = tvec.ravel()
    T_base_qr = T_BASE_CAM @ T_cam_qr
    p_base = T_base_qr[:3, 3]
    yaw = float(np.degrees(np.arctan2(T_base_qr[1, 0], T_base_qr[0, 0])))
    yaw = ((yaw + 45) % 90) - 45
    centro_px = esquinas.mean(axis=0)
    print(f"[F4] Centro px={centro_px.round(1)} | dist cámara={np.linalg.norm(tvec):.0f} mm | base xyz={p_base.round(1)} | yaw={yaw:.1f}")
    return {"centro_px": centro_px, "esquinas_px": esquinas, "p_base": p_base, "yaw": yaw}


def objetivo_garra(loc):
    x, y, z_qr = loc["p_base"] + OFFSET_PICK
    z_agarre = max(z_qr - CUBO_LADO_MM / 2.0 + OFFSET_Z_AGARRE, Z_MINIMO_SEGURO)
    if not (X_RANGO[0] <= x <= X_RANGO[1] and Y_RANGO[0] <= y <= Y_RANGO[1]):
        print(f"[F4] Objetivo fuera de rango de trabajo: x={x:.0f}, y={y:.0f}")
        return None
    return float(x), float(y), float(z_agarre), loc["yaw"]


def recoger_cubo(mc, objetivo):
    global COORDENADAS_RECOGIDA
    x, y, z, yaw = objetivo
    rx, ry, rz = ORIENTACION_GARRA
    if USAR_YAW_CUBO:
        rz = rz + yaw
    mc.set_gripper_value(GARRA_ABIERTA, VEL_GARRA)
    time.sleep(0.8)
    mover_coords(mc, [x, y, z + Z_APROXIMACION_EXTRA, rx, ry, rz], modo=0)
    print("[F5] Garra sobre el cubo.")
    mover_coords(mc, [x, y, z, rx, ry, rz], modo=1)
    print("[F5] Altura de recogida alcanzada.")
    mc.set_gripper_value(GARRA_CERRADA, VEL_GARRA)
    time.sleep(0.8)
    c = mc.get_coords()
    COORDENADAS_RECOGIDA = list(c) if c else [x, y, z, rx, ry, rz]
    print(f"[F5] Coordenadas de recogida guardadas: {COORDENADAS_RECOGIDA}")
    mover_coords(mc, [x, y, z + Z_LEVANTAR_EXTRA, rx, ry, rz], modo=1)
    return verificar_recogida(mc)


def verificar_recogida(mc):
    time.sleep(0.5)
    valor = mc.get_gripper_value()
    print(f"[F5] Apertura de garra: {valor}")
    if valor is None or valor < 0:
        print("[F5] No se pudo leer la garra; verificación no concluyente.")
        return False
    exito = valor > GARRA_MIN_CON_OBJETO
    print("[F5] Cubo sujetado correctamente." if exito else "[F5] FALLO: la garra cerró vacía.")
    return exito

def ir_a_angulos(mc, angulos, espera=0.5):
    mc.sync_send_angles(angulos, VEL_MOV_FAST, timeout=5)
    time.sleep(espera)

def cambiar_cubo(mc, coords_recogida):
    print("[C1] Pose inicial con el cubo...")
    ir_a_angulos(mc, POSE_INICIAL)

    print("[C2] Dejando...")
    ir_a_angulos(mc, ANGULOS_DEJAR)
    mc.set_gripper_value(GARRA_ABIERTA, VEL_GARRA)
    time.sleep(0.8)

    # 3) Pose inicial
    ir_a_angulos(mc, POSE_INICIAL)

    print("[C3] Recogiendo...")
    ir_a_angulos(mc, ANGULOS_ALMACEN)
    mc.set_gripper_value(GARRA_CERRADA, VEL_GARRA)
    time.sleep(0.8)

    # 5) Pose inicial
    ir_a_angulos(mc, POSE_INICIAL)

    # 6) Volver al punto de recogida de la búsqueda
    print("[C4] Volviendo al punto de recogida...")
    mc.sync_send_coords(coords_recogida, VEL_MOV)
    time.sleep(0.8)
    mc.set_gripper_value(GARRA_ABIERTA, VEL_GARRA)
    time.sleep(0.5)
    print("[OK] Cambio de cubo completado.")


def main(mc, cap):
    # CAMBIO: usa el brazo y la cámara ya abiertos (antes los volvía a abrir y la cámara quedaba tomada)
    # y no cierra la cámara al salir, así se puede volver a correr.
    if T_BASE_CAM is None:
        print("Falta T_base_cam: corre primero el paso 2.")
        return
    print("[F0] Yendo a la pose de monitoreo...")
    ir_a_pose_monitoreo(mc)
    ok, frame = cap.read()
    if not ok:
        print("[!] La cámara no entrega imágenes: corre de nuevo el paso 1 (¿se ejecutó 'Cerrar'?).")
        return
    gris_previo = preprocesar(frame)
    print("[F1] Monitoreando: es NORMAL que se quede corriendo [*] hasta que pongas el cubo. "
          "(botón ■ Interrumpir para salir)")
    # NUEVO: un mensaje cada 5 s para saber que está vivo y cuánto movimiento ve
    t_aviso, n_frames, area_max, sin_frames = time.time(), 0, 0.0, 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                sin_frames += 1
                if sin_frames == 2:
                    print("[!] La cámara dejó de entregar imágenes (cap.read sin frames 4 s).")
                continue
            sin_frames = 0
            n_frames += 1
            gris = preprocesar(frame)
            area = area_movimiento(gris_previo, gris)
            area_max = max(area_max, area)
            if time.time() - t_aviso >= 5.0:
                dt = time.time() - t_aviso
                print(f"  ...esperando: {n_frames / dt:.1f} fps, movimiento máx {area_max:.0f} px² "
                      f"(dispara con > {AREA_MIN_MOVIMIENTO})")
                t_aviso, n_frames, area_max = time.time(), 0, 0.0
            if area <= AREA_MIN_MOVIMIENTO:
                gris_previo = gris
                continue
            print("[F2] Movimiento detectado -> buscando tag...")
            resultado = buscar_qr_estable(cap)
            if resultado is None:
                print("[F3] Sin tag válido: movimiento descartado.")
                ok, frame = cap.read()
                gris_previo = preprocesar(frame)
                continue
            texto, esquinas = resultado
            print(f"[F3] Tag válido: '{texto}' -> el objetivo llegó.")
            loc = localizar_cubo(esquinas)
            objetivo = objetivo_garra(loc) if loc else None
            if objetivo is None:
                ok, frame = cap.read()
                gris_previo = preprocesar(frame)
                continue
            if recoger_cubo(mc, objetivo):
                print(f"[OK] Cubo recogido. Coordenadas guardadas: {COORDENADAS_RECOGIDA}")
                time.sleep(0.8)
                cambiar_cubo(mc, COORDENADAS_RECOGIDA)
                ir_a_pose_monitoreo(mc)
                continue
            print("[!] Recogida fallida, reintentando monitoreo.")
            mc.set_gripper_value(GARRA_ABIERTA, VEL_GARRA)
            time.sleep(0.8)
            ir_a_pose_monitoreo(mc)
            ok, frame = cap.read()
            gris_previo = preprocesar(frame)
    except KeyboardInterrupt:
        print("\nInterrumpido por el usuario.")


# ---------- calibración (era el bloque comentado de Sergio) ----------
def ajustar_transformacion(pts_cam, pts_base):
    # Transformación rígida (Kabsch) cámara -> base.
    A, B = np.array(pts_cam), np.array(pts_base)
    ca, cb = A.mean(axis=0), B.mean(axis=0)
    U, _, Vt = np.linalg.svd((A - ca).T @ (B - cb))
    R = Vt.T @ U.T
    if np.linalg.det(R) < 0:
        Vt[-1] *= -1
        R = Vt.T @ U.T
    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = cb - R @ ca
    return T


def bloquear_servos(mc):
    # Vuelve a energizar los motores (distintas versiones de pymycobot).
    for intento in (lambda: mc.focus_all_servos(),
                    lambda: [mc.focus_servo(i) or time.sleep(0.05) for i in range(1, 7)],
                    lambda: mc.power_on()):
        try:
            intento()
            return
        except AttributeError:
            pass


def calibrar_T_base_cam(mc, cap, n_puntos=6, max_intentos=12):
    # CAMBIO: junta exactamente n_puntos válidos (antes un punto fallido se perdía) y avisa por punto.
    global T_BASE_CAM
    pts_cam, pts_base, intentos = [], [], 0
    while len(pts_cam) < n_puntos and intentos < max_intentos:
        intentos += 1
        k = len(pts_cam) + 1
        ir_a_pose_monitoreo(mc)
        time.sleep(1.0)
        input(f"\nPunto {k}/{n_puntos}: pon el cubo en un lugar NUEVO (tag arriba, visible) y pulsa Enter...")
        for _ in range(5):
            cap.read()
        r = buscar_qr_estable(cap)
        if r is None:
            print("No se vio el tag quieto: repite este punto.")
            continue
        pnp = pnp_tag(r[1])
        if pnp is None:
            print("solvePnP falló: repite este punto.")
            continue
        tvec = pnp[1].ravel()
        mc.release_all_servos()
        input("Brazo LIBRE: sostenlo y lleva la PUNTA de la garra al CENTRO del tag, "
              "con la garra vertical hacia abajo. Pulsa Enter cuando toque...")
        c = mc.get_coords()
        bloquear_servos(mc)
        time.sleep(0.5)
        if not c:
            print("No se leyeron coordenadas: repite este punto.")
            continue
        pts_cam.append(tvec)
        pts_base.append(c[:3])
        print(f"  cam={np.round(tvec, 1)}  base={np.round(c[:3], 1)}")
    if len(pts_cam) < 4:
        print(f"Solo {len(pts_cam)} puntos válidos: hacen falta al menos 4. No se guardó nada.")
        return None
    T = ajustar_transformacion(pts_cam, pts_base)
    err = [np.linalg.norm((T @ np.append(a, 1))[:3] - b) for a, b in zip(pts_cam, pts_base)]
    for i, e in enumerate(err, 1):
        print(f"  punto {i}: {e:.1f} mm" + ("   <- revisar" if e > 15 else ""))
    print(f"\nError medio: {np.mean(err):.1f} mm (debe ser < 10 mm)")
    np.save(ARCHIVO_T, T)
    T_BASE_CAM = T
    print(f"Guardada en {ARCHIVO_T} y ya en uso.\n", np.round(T, 3))
    return T
