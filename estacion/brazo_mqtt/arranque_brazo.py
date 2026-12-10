"""Todo lo de un brazo en una celda, sin el notebook de Sergio: abre el brazo, la cámara y la estación.

    from arranque_brazo import iniciar
    puesto = iniciar(n=1, broker="172.51.9.5")          # n: estación 1 a 4; broker: la PC del lab
    puesto = iniciar(n=1, broker="172.51.9.5", mover=False)   # sin mover el brazo

Si el brazo no abre o un movimiento falla, la estación NO responde ok por su cuenta: pide que una
persona haga el cambio y pulse "Listo, cambio hecho a mano". Eso es una INTERVENCIÓN: declararla.
Se puede volver a correr la celda: reutiliza el brazo y la cámara ya abiertos.
"""
import json
import os
import sys
import threading
import time

from cambio_sergio import ARCHIVO_CUNA, ErrorBrazo, crear_cambio, registrar_cuna
from estacion_brazo import Estacion

PUERTOS = ("/dev/ttyUSB0", "/dev/ttyTHS1", "/dev/ttyUSB1", "/dev/ttyACM0")
QUE_HACER = {None: "pon A en la cuna", "A": "saca A y pon B", "B": "saca B y pon C", "C": "saca C"}
ARCHIVO_POSES = "poses_estacion{n}.json"


def _hardware():
    """Brazo y cámara abiertos: viven fuera del módulo para sobrevivir a recargarlo."""
    return sys.__dict__.setdefault("_eq05_hw", {})


def abrir_brazo(S):
    h = _hardware()
    if "mc" not in h:
        errores = []
        for puerto in [p for p in PUERTOS if os.path.exists(p)]:
            try:
                mc = S.MyCobot(puerto, S.BAUDIOS)
                time.sleep(0.5)
                angulos = mc.get_angles()
                if isinstance(angulos, (list, tuple)) and len(angulos) == 6:
                    print(f"Brazo abierto en {puerto}: {[round(a) for a in angulos]}")
                    h["mc"] = mc
                    break
                errores.append(f"{puerto}: no responde ({angulos!r})")
            except Exception as e:
                errores.append(f"{puerto}: {e}")
        else:
            raise ErrorBrazo("no abre el brazo. " + ("; ".join(errores) or "no hay puerto serial") +
                             ". ¿Otro notebook lo tiene abierto?")
    return h["mc"]


def abrir_camara(S):
    h = _hardware()
    if "cap" not in h:
        for i in (0, 1):
            S.CAMARA_ID = i
            try:
                h["cap"] = S.inicializar_camara()
                break
            except Exception as e:
                print(f"Cámara {i}: {e}")
        else:
            print("Sin cámara: el brazo usará solo las posiciones enseñadas a mano.")
    return h.get("cap")


class BrazoVigilado:
    """El brazo, pero cualquier orden falla después de PARAR: corta la secuencia que esté en curso
    (parar solo el movimiento actual no basta, la secuencia mandaría el siguiente)."""

    def __init__(self, mc, puesto):
        self._mc, self._puesto = mc, puesto

    def __getattr__(self, nombre):
        f = getattr(self._mc, nombre)
        if not callable(f):
            return f

        def orden(*a, **k):
            if self._puesto.abortar:
                raise ErrorBrazo("brazo parado con el botón")
            return f(*a, **k)
        return orden


class Puesto:
    """Una estación con su brazo. `cambio` intenta con el brazo y, si falla, espera a la persona."""

    def __init__(self, n, S=None, mc=None, cap=None, t_mano=150.0, log=print):
        self.abortar = False
        self.mc_real = mc
        mc = None if mc is None else BrazoVigilado(mc, self)
        self.n, self.S, self.mc, self.cap, self.t_mano, self.log = n, S, mc, cap, t_mano, log
        self.mover = mc is not None
        self.listo = threading.Event()
        self.esperando = None            # qué tiene que hacer la persona, o None
        self.a_mano = 0
        self.aviso = lambda texto: None  # lo pone el panel
        self.ocupado = threading.Lock()
        if S is not None:
            S.mc, S.cap = mc, cap
            if cap is None:
                S.__dict__.pop("cap", None)
            self.cargar_poses()

    # ------------------------------------------------------------ cambio (lo llama la estación)
    def cambio(self, pieza_trae, pose):
        with self.ocupado:
            if self.mover:
                try:
                    crear_cambio(self.S.__dict__, self.n)(pieza_trae, pose)
                    return
                except Exception as e:
                    self.log(f"E{self.n}: el brazo falló: {e}")
                    if not self.abortar:
                        self._retirar()
            self._esperar_persona(pieza_trae)

    def _retirar(self):
        try:
            self.S.ir_a_angulos(self.mc, self.S.POSE_INICIAL)
            self.S.ir_a_pose_monitoreo(self.mc)
        except Exception as e:
            self.log(f"E{self.n}: no pude retirar el brazo: {e}. Retíralo a mano antes de pulsar Listo.")

    def _esperar_persona(self, pieza_trae):
        self.listo.clear()
        self.esperando = QUE_HACER.get(pieza_trae, "?")
        texto = f"A MANO: {self.esperando}, y pulsa LISTO (tienes {self.t_mano:.0f} s). Declarar la intervención."
        self.log(f"E{self.n}: {texto}")
        self.aviso(texto)
        hecho = self.listo.wait(self.t_mano)
        self.esperando = None
        self.aviso("")
        if not hecho:
            raise ErrorBrazo("nadie confirmó el cambio a mano")
        self.a_mano += 1
        self.log(f"E{self.n}: cambio a mano confirmado ({self.a_mano} en total): es una intervención")

    def confirmar(self):
        if self.esperando is None:
            self.log("No hay ningún cambio a mano pendiente.")
        else:
            self.listo.set()

    # ------------------------------------------------------------ preparar el brazo
    def soltar_brazo(self):
        self.log("SUJETA EL BRAZO: se afloja en 3 s")
        time.sleep(3)
        self.mc.release_all_servos()

    def fijar_brazo(self):
        self.S.bloquear_servos(self.mc)

    def cargar_poses(self):
        ruta = ARCHIVO_POSES.format(n=self.n)
        if os.path.exists(ruta):
            with open(ruta) as f:
                for nombre, ang in json.load(f).items():
                    setattr(self.S, nombre, ang)
            print(f"Posiciones enseñadas cargadas de {ruta}")

    def guardar_pose(self, nombre):
        """Con el brazo llevado a mano: ANGULOS_ALMACEN o ANGULOS_DEJAR."""
        ang = self.mc.get_angles()
        if not ang or len(ang) != 6:
            raise ErrorBrazo(f"no se leyeron los ángulos: {ang!r}")
        ruta, d = ARCHIVO_POSES.format(n=self.n), {}
        if os.path.exists(ruta):
            with open(ruta) as f:
                d = json.load(f)
        d[nombre] = [round(a, 1) for a in ang]
        with open(ruta, "w") as f:
            json.dump(d, f)
        setattr(self.S, nombre, d[nombre])
        self.log(f"{nombre} = {d[nombre]}")

    def guardar_cuna(self):
        """Con la garra llevada a mano al cubo en la cuna (garra vertical)."""
        c = self.mc.get_coords()
        if not c or len(c) != 6:
            raise ErrorBrazo(f"no se leyeron las coordenadas: {c!r}")
        d = {"x": c[0], "y": c[1], "z": c[2], "yaw": 0.0, "ts": time.time()}
        with open(ARCHIVO_CUNA.format(n=self.n), "w") as f:
            json.dump(d, f)
        self.log(f"Cuna de E{self.n}: {d}")

    def probar(self, pieza="auto"):
        """Un cambio en seco, sin carrito. pieza: lo que 'trae' el carrito (auto: lo de esta estación)."""
        if pieza == "auto":
            pieza = {1: None, 2: "A", 3: "B", 4: "C"}[self.n]
        if not self.ocupado.acquire(blocking=False):
            self.log("El brazo está ocupado con otro cambio")
            return
        t0 = time.time()
        try:
            crear_cambio(self.S.__dict__, self.n)(pieza, (0.0, 0.0, 0.0))
            self.log(f"Prueba OK en {time.time() - t0:.0f} s")
        except Exception as e:
            self.log(f"Prueba FALLÓ a los {time.time() - t0:.0f} s: {e}")
            if not self.abortar:
                self._retirar()
        finally:
            self.ocupado.release()

    def usar_brazo(self):
        self.abortar, self.mover = False, self.mc is not None
        self.log("Brazo activo" if self.mover else "Este brazo no abrió: solo a mano")

    def parar(self):
        self.abortar, self.mover = True, False
        if self.mc_real is not None:
            self.mc_real.stop()
        self.log("Brazo PARADO. Los próximos cambios son a mano (botón 'Usar brazo' para volver).")


def panel(p, est):
    """Botones en el notebook."""
    import ipywidgets as W
    from IPython.display import display
    salida = W.Output(layout={"border": "1px solid #bbb", "max_height": "220px", "overflow": "auto"})
    cartel = W.HTML()

    def log(*a):
        salida.append_stdout(" ".join(str(x) for x in (time.strftime("%H:%M:%S"), *a)) + "\n")

    def poner_aviso(texto):
        cartel.value = (f"<div style='background:#b00020;color:#fff;font-size:20px;padding:10px'>{texto}</div>"
                        if texto else "")
    p.log, est.log, p.aviso = log, log, poner_aviso

    def boton(texto, f, estilo="", ancho="190px"):
        b = W.Button(description=texto, button_style=estilo, layout={"width": ancho})

        def al_pulsar(_):
            def correr():
                try:
                    f()
                except Exception as e:
                    log("ERROR:", e)
            threading.Thread(target=correr, daemon=True).start()
        b.on_click(al_pulsar)
        return b

    filas = [cartel,
             W.HBox([boton("Listo, cambio hecho a mano", p.confirmar, "success", "260px"),
                     boton("PARAR BRAZO", p.parar, "danger"), boton("Usar brazo", p.usar_brazo),
                     boton("Estado", lambda: log(est.estado(), "| brazo", "sí" if p.mover else "a mano"))])]
    if p.mc is not None:
        filas += [W.HBox([boton("1 Soltar brazo", p.soltar_brazo, "warning"),
                          boton("2 Guardar ALMACÉN", lambda: p.guardar_pose("ANGULOS_ALMACEN")),
                          boton("2 Guardar DEJAR", lambda: p.guardar_pose("ANGULOS_DEJAR")),
                          boton("2 Guardar CUNA", p.guardar_cuna), boton("3 Fijar brazo", p.fijar_brazo, "warning")]),
                  W.HBox([boton("Pose de monitoreo", lambda: p.S.ir_a_pose_monitoreo(p.mc)),
                          boton("Cuna con la cámara", lambda: log(registrar_cuna(p.S.__dict__, p.n))),
                          boton("Probar un cambio", p.probar, "info")])]
    filas.append(salida)
    display(W.VBox(filas))
    if p.cap is not None:
        display(p.S.imgbox, p.S.salida_visor)
        h = _hardware()
        if h.get("visor"):
            h["visor"]()
        h["visor"] = p.S.ver_camara_en_vivo(p.cap, fps=8)


def _anunciar(est):
    """eq05/brazo/<n>: la estación simulada de la laptop se apaga sola al ver este aviso."""
    while est._vivo.is_set():
        est.cl.publish(f"eq05/brazo/{est.n}", "1")
        time.sleep(1.0)


def iniciar(n, broker, mover=True, puerto=1883, con_panel=True):
    h = _hardware()
    if h.get("est") is not None:
        h["est"].detener()
        time.sleep(0.5)
    S = mc = cap = None
    if mover:
        try:
            import brazo_sergio as S
            mc = abrir_brazo(S)
            cap = abrir_camara(S)
            mc.set_gripper_value(S.GARRA_ABIERTA, S.VEL_GARRA)
            S.ir_a_pose_monitoreo(mc)
        except Exception as e:
            print(f"EL BRAZO NO ESTÁ DISPONIBLE: {e}\nLa estación sigue, con los cambios A MANO.")
            mc = None
    p = Puesto(n, S, mc, cap)
    est = h["est"] = Estacion(n=n, broker=broker, puerto=puerto, cambio=p.cambio)
    p.est = est
    if con_panel:
        try:
            panel(p, est)
        except Exception as e:
            print(f"Sin botones ({e}). Para confirmar un cambio a mano: puesto.confirmar()")
    est.iniciar()
    threading.Thread(target=_anunciar, args=(est,), daemon=True).start()
    return p
