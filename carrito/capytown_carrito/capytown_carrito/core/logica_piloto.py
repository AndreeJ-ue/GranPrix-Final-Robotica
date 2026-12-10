"""Lógica completa del piloto, sin ROS: máquina de estados, tramos, acople, reset de pose y recalibración.

El nodo `piloto` solo traduce: le pasa a esta clase la odometría, las lecturas del tag, lo que llega
de Race Control y de las estaciones, y llama a `paso(t)` a 30 Hz. `paso` devuelve (v, w) y los
mensajes que hay que publicar. Así se prueba entera contra un mundo simulado (core/mundo.py).

Recorrido de una parada (sección 7 del reto):
  NAVEGANDO: giro y recta en lazo abierto con las escalas, hasta `pre_dock` (15 cm) antes de la cruz
  -> ACOPLANDO, "aproximando": sin frenar, cada lectura del tag resetea map->odom y el control polar
      entra de frente a la cruz. La primera lectura recalibra cd y ca con el tramo recién hecho.
      (Probado en la simulación: frenar en la cruz y corregir después obliga a retroceder ~14 cm y
      volver a entrar, ~3,5 s por intento, y con 2-5 cm de error de llegada agotaba los reintentos.)
  -> "midiendo": quieto, mediana de varias lecturas; si está fuera de tolerancia, maniobra y vuelve a
      medir (máx. 2 reintentos, no son intervención)
  -> ESPERANDO: publica la solicitud con la pose; la estación pasa a CAMBIANDO (o rechaza: reacoplar)
  -> INTERCAMBIO: espera el resultado ok -> pieza nueva; tras E4 cierra la vuelta
  -> SALIENDO: planea el tramo al siguiente dock desde la pose medida -> NAVEGANDO

Marcos: `pose_map = map_odom ∘ pose_odom`. La lectura del tag `rel` = (dx, dy, dth) es la pose del
carrito en el marco del dock, que es exactamente lo que va en la solicitud (dth se pasa a grados
en contrato.solicitud).
"""
import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from . import contrato
from .acople import Acople
from .calibracion import Calibrador
from .fsm import Estado, Maquina
from .geometria import SIGUIENTE, TOL_ANG, TOL_POS, componer, error_dock, pose_dock, relativa, wrap
from .planificador import perfil, planear
from .vigilancia import PAUSA_PILOTO
from .vision import promediar

Pose = Tuple[float, float, float]


@dataclass
class Parametros:
    equipo: int = 5
    vueltas: int = 4
    v: float = 0.10                 # m/s en las rectas
    w: float = 0.5                  # rad/s en los giros
    alpha: float = 0.35             # paso de la recalibración
    n_lecturas: int = 5             # lecturas del tag para la mediana
    asentar: float = 0.25           # s quieto antes de medir
    t_sin_tag: float = 1.5          # s sin ver el tag -> cuenta como reintento
    reintentos: int = 2             # por parada, automáticos (no son intervención)
    reenvio: float = 1.5            # s sin respuesta de la estación -> reenviar la solicitud una vez
    pre_dock: float = 0.15          # m antes de la cruz donde termina el lazo abierto
    t_aproximacion: float = 8.0     # s máximo de la entrada guiada por el tag
    k_rumbo: float = 0.0            # retención de rumbo con la IMU en la recta (0 = lazo abierto puro)
    w_rumbo_max: float = 0.15       # rad/s máximo de esa corrección
    sesgo_alpha: float = 0.02       # paso del estimador del sesgo del giróscopo (con el carrito quieto)
    edad_max_tag: float = 0.30      # s: una lectura más vieja que esto se descarta (memoria de Simón, V2.4)
    desfase_odom: float = 0.06      # s: máxima distancia entre la foto y la odometría que se le asocia
    cola: float = 0.45              # m antes de la cruz donde espera si la estación está ocupada
    no_admitidas_max: int = 3       # rechazos sin haber visto nuestro CAMBIANDO antes de contar reintento
    t_reintentar_cola: float = 4.0  # s en la cruz sin cambio de estado: vuelve a pedir igual
    # Giro cerrado con la odometría (RC-0 calibró r y b_eff: 357° reales contra 361° de /odom; en
    # RC-1 el giro de 90° con /odom quedó a 1,9°). El carrito real gira ~0,82 de lo comandado y varía
    # ±6° entre giros: por tiempo no alcanza. Con giro_odom el giro termina cuando /odom llega al
    # rumbo pedido, y la retención de la recta (k_rumbo) también usa el rumbo de /odom, no la IMU.
    giro_odom: bool = False
    kp_giro: float = 1.5            # rad/s por rad de error
    w_giro_min: float = 0.25        # rad/s: zona muerta del giro en el sitio (~0,2 en RC-1)
    tol_giro: float = math.radians(2.0)
    # Acople suave (7 dic): las ganancias de la simulación ideal eran bruscas para el carrito real,
    # que tarda en responder. Simulado con 0,15-0,3 s de retardo: actuales 23/32 y 0/32 vueltas;
    # suaves 32/32 y 32/32. Velocidad 0,07 m/s y giro 0,4 rad/s como máximo en el acople.
    acople_suave: bool = False
    # s máximos esperando el resultado con la estación en CAMBIANDO. El brazo real (Sergio: buscar el
    # cubo con la cámara, sacarlo, dejarlo, tomar otro y ponerlo) tarda bastante más que los 12 s
    # pensados para el supervisor del curso. Pasado esto el carrito da FALLA.
    t_intercambio: float = 12.0
    # 10 dic: "apuntar al tag". La odometría no da un rumbo fiable (al girar en marcha cree girar
    # bastante más de lo real: terminó 14° desviado y a 40 cm de E2). El tag se ve desde 1,9 m, justo
    # después del giro: se usa su dirección y distancia, sin rumbo. Gira con /odom, centra el tag en
    # el sitio a pulsos, avanza hacia él y para a tag_en_dock[0]. El tag perdido se busca girando.
    apuntar: bool = False
    k_beta_tag: float = 1.2             # rad/s por rad de dirección al tag
    w_tag: float = 0.25                 # rad/s máximo en marcha
    edad_visto: float = 0.45            # s: la última lectura sirve para guiar
    tol_apuntar: float = math.radians(4.0)
    v_acople: float = 0.08
    acople_linea: bool = False          # entrada por línea (ver Acople.linea)
    dist_max_tag: float = 0.8           # m de la cruz: una lectura más lejana es otro tag con el mismo ID
                                        # (10 dic: vio un "1" a 2,3 m y la pose saltó hasta allá)
    frac_listo: float = 0.6             # fracción de la tolerancia del contrato (4 cm, 6°) con la que pide el pit
    t_acoplando: float = 20.0           # s máximos en ACOPLANDO
    # Filtro de saltos de /odom (7 dic: en el carrito /odom saltó -15 m y +54° en una recta de 2 m).
    # Entre dos mensajes (11-20 Hz) el carrito avanza ~1 cm y gira ~4°: un paso mayor es un salto y
    # se descarta; la pose sigue desde ahí con los incrementos buenos.
    salto_pos: float = 0.15
    salto_ang: float = math.radians(30.0)
    # Rumbo de las lecturas del tag (7 dic). Con el tag de 6 cm la cámara real no ve el giro del
    # carrito: solvePnP da el tag "de frente" (5 cm a la izquierda y 10° a la izquierda se leen
    # igual). Con rumbo_vision False la lectura conserva solo la POSICIÓN del tag respecto al
    # carrito (distancia y dirección, que sí son fiables) y el rumbo sale de map->odom: al inicio
    # se supone el carrito alineado en la cruz (lo pone la persona) y después lo sigue /odom.
    rumbo_vision: bool = True
    tag_en_dock: tuple = (0.38, 0.0)   # m: centro del tag en el marco del dock (= T de vision.yaml)
    # 7 dic: el carrito dio 2,5 vueltas en el sitio con la pose creída quieta: /odom dejó de
    # cambiar (corte de micro-ROS / ESP32; la IMU también se cortaba). Sin /odom fresca no se mueve,
    # y si al girar /odom no avanza, FALLA en vez de girar a ciegas.
    odom_max: float = 0.5            # s sin /odom -> quieto hasta que vuelva
    giro_chequeo: float = 1.5        # s girando: /odom debe haber girado al menos giro_min_avance
    giro_min_avance: float = math.radians(8.0)


ACOPLE_SUAVE = dict(v_max=0.07, w_max=0.4, k_rho=0.8, k_alpha=1.2, k_beta=-0.6, k_th_atras=1.0,
                    k_y_atras=1.5, k_giro=1.0, tol_fin_ang=math.radians(2.5), pausa_giro=0.5)


@dataclass
class RegistroPit:
    """Una fila de pits.csv (sección 9 del reto)."""
    vuelta: int
    estacion: int
    llegada: float
    e_pos_antes: Optional[float] = None
    e_ang_antes: Optional[float] = None
    e_pos_despues: Optional[float] = None
    e_ang_despues: Optional[float] = None
    reintentos: int = 0
    t_pit: Optional[float] = None
    cd: float = 1.0
    ca: float = 1.0
    pieza: Optional[str] = None


class LogicaPiloto:
    def __init__(self, p: Optional[Parametros] = None):
        self.p = p or Parametros()
        self.fsm = Maquina(0.0)
        self.cal = Calibrador(alpha=self.p.alpha)
        self.acople = Acople(w_min_giro=self.p.w_giro_min if self.p.giro_odom else 0.0)
        if self.p.acople_suave:
            for k, v in ACOPLE_SUAVE.items():
                setattr(self.acople, k, v)
        self.acople.linea = self.p.acople_linea
        if self.p.acople_linea:
            self.acople.pendiente, self.acople.v_max = 5.0, 0.08
        self.dock = 1                       # dock donde está o hacia el que va
        self.vuelta = 1
        self.pieza: Optional[str] = None
        self.pose_odom: Optional[Pose] = None
        self.odom_crudo: Optional[Pose] = None
        self.saltos_odom = 0
        self.t_odom: Optional[float] = None
        self.cortes_odom = 0
        self.chequeo_giro: Optional[tuple] = None   # (t, rumbo) al último control de avance del giro
        self.giro_sin_odom = False
        self.rumbo_fijo = False                     # map->odom ya tiene el rumbo (rumbo_vision False)
        self.corregir_rumbo_tramo = False           # falta corregir el rumbo con la llegada de este tramo
        self.delta_rumbo = 0.0                      # corrección medida, hasta que map->odom la absorba
        self.correcciones_rumbo: List[float] = []   # grados, una por tramo (para el informe)
        self.map_odom: Pose = (0.0, 0.0, 0.0)
        self.lecturas: List[Tuple[float, Pose, Pose]] = []     # (t de la foto, rel en el dock, odom en ese instante)
        self.hist_odom: List[Tuple[float, Pose]] = []          # (t, pose_odom) de los últimos ~2 s
        self.tags_descartados = {"vieja": 0, "sin_odom": 0, "lejos": 0}
        self.visto: Optional[tuple] = None          # (t, px, py): tag en el marco del carrito
        self.sub = "giro"                           # NAVEGANDO con apuntar: giro | apunta | recta
        self.t_sub = 0.0
        self.pulso = (0.0, -1.0, -1.0)              # (w, gira hasta, quieto hasta)
        self.yaw_recta: Optional[float] = None
        self.busca_n = 0
        self.t_usada = -1.0
        self.odom_fin_lazo: Optional[Pose] = None
        self.tramo = None
        self.t_tramo = 0.0
        self.inicio_tramo: Optional[Pose] = None
        self.autorizado = False             # turno.autorizado, y solo si es para la tanda en curso
        self.tanda: Optional[str] = None            # la de granprix/carrera/estado
        self.tanda_turno: Optional[str] = None      # la de granprix/eq05/turno
        self.tanda_activa: Optional[str] = None     # la tanda en la que arrancamos
        self.fase: Optional[str] = None
        self.en_tanda = False
        self.roja = False
        self.pedido_iniciar = False
        self.resultado: Optional[dict] = None
        self.estado_estacion = {}
        # 5 equipos comparten las 4 cruces. El carrito NO puede leer granprix/estacion/<n>/turno
        # (ACL del contrato): la ocupación se deduce del estado. Si el profe lo habilita, el turno
        # llega por estacion_turno y manda sobre la deducción.
        self.turno_estacion = {}                    # n -> equipo con el turno (None = nadie)
        self.cambios_estacion = {n: 0 for n in (1, 2, 3, 4)}
        self.marca_estacion = 0                     # cambios de la estación del dock al pedir o encolar
        self.vio_cambiando = False                  # la estación pasó a CAMBIANDO después de nuestra solicitud
        self.no_admitidas = 0
        self.cola_desde: Optional[float] = None
        self.cola_en_cruz = False
        self.nav_restante: Optional[float] = None   # límite de NAVEGANDO que quedaba al encolar
        self.modo = "midiendo"
        self.t_modo = 0.0
        self.reintentos = 0
        self.reenviado = False
        self.t_solicitud = 0.0
        self.solicitud_msg: Optional[dict] = None
        self.t_inicio_vuelta: Optional[float] = None
        self.pit: Optional[RegistroPit] = None
        self.pits: List[RegistroPit] = []
        self.pausa_desde: Optional[float] = None
        self.motivo_falla = ""
        self.detenido = False               # el vigilante frena las ruedas (E-STOP, sin broker, roja)
        # IMU: rumbo integrado del giróscopo, con el sesgo estimado mientras el carrito está quieto
        self.yaw_imu: Optional[float] = None
        self.t_imu: Optional[float] = None
        self.sesgo = 0.0
        self.quieto_desde: Optional[float] = 0.0
        self.yaw_inicio: Optional[float] = None     # al empezar el tramo
        self.giro_imu: Optional[float] = None       # giro medido por la IMU al terminar el giro del tramo
        self.imu_valida = True                      # se apaga si la IMU no coincide con el giro comandado
        self.motivo_imu = ""
        self.yaw_inicio_odom: Optional[float] = None
        self.giro_hecho = True

    # ================================================================ entradas

    def odom(self, pose: Pose, t: Optional[float] = None):
        """Con `t` (hora de la odometría) se guarda un historial para asociar cada foto con la
        odometría de su instante, no con la del momento en que llega la lectura.
        La pose que se usa es la cruda sin sus saltos (ver salto_pos / salto_ang)."""
        cruda = tuple(pose)
        if self.odom_crudo is not None and self.pose_odom is not None:
            paso = relativa(self.odom_crudo, cruda)           # incremento en el marco del carrito
            if math.hypot(paso[0], paso[1]) > self.p.salto_pos or abs(paso[2]) > self.p.salto_ang:
                self.saltos_odom += 1
                paso = (0.0, 0.0, 0.0)
            pose = componer(self.pose_odom, paso)
        self.odom_crudo = cruda
        self.pose_odom = pose
        if t is not None:
            self.t_odom = t
        if t is not None:
            self.hist_odom.append((t, pose))
            if self.hist_odom[0][0] < t - 2.0:
                self.hist_odom = [x for x in self.hist_odom if x[0] >= t - 2.0]

    def _odom_en(self, t: float) -> Optional[Pose]:
        """Odometría del instante `t`, interpolada; None si no hay una muestra a menos de `desfase_odom`."""
        h = self.hist_odom
        if not h:
            return self.pose_odom                   # sin historial (nodo viejo o prueba): la última
        i = next((k for k, x in enumerate(h) if x[0] >= t), len(h))
        if 0 < i < len(h):
            (t0, p0), (t1, p1) = h[i - 1], h[i]
            if t1 - t0 > 2 * self.p.desfase_odom:
                cerca = min((h[i - 1], h[i]), key=lambda x: abs(x[0] - t))
                return cerca[1] if abs(cerca[0] - t) <= self.p.desfase_odom else None
            a = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
            return (p0[0] + a * (p1[0] - p0[0]), p0[1] + a * (p1[1] - p0[1]), wrap(p0[2] + a * wrap(p1[2] - p0[2])))
        tc, pc = h[0] if i == 0 else h[-1]
        return pc if abs(tc - t) <= self.p.desfase_odom else None

    def tag(self, t: float, dock: int, rel: Pose, ahora: Optional[float] = None):
        """Lectura del tag tomada en `t` (hora de la foto). Con `ahora` (hora de llegada) se descarta
        si tiene más de `edad_max_tag`: con el carrito moviéndose, una foto vieja resetearía la pose
        a donde estaba hace un rato (en la simulación de Simón, V2.4, la latencia de 240 ms hacía
        fallar el acople). La odometría que se le asocia es la del instante de la foto."""
        if dock != self.dock or self.pose_odom is None:
            return
        if self.p.apuntar:
            return self._tag_apuntar(t, rel, ahora)
        if math.hypot(rel[0], rel[1]) > self.p.dist_max_tag:
            self.tags_descartados["lejos"] += 1
            return
        if ahora is not None and not -0.05 <= ahora - t <= self.p.edad_max_tag:
            self.tags_descartados["vieja"] += 1
            return
        od = self._odom_en(t)
        if od is None:
            self.tags_descartados["sin_odom"] += 1
            return
        if not self.p.rumbo_vision:
            rel = self._rel_con_rumbo_odom(dock, rel, od)
        self.lecturas.append((t, rel, od))
        del self.lecturas[:-20]

    def _tag_apuntar(self, t: float, rel: Pose, ahora: Optional[float]):
        if ahora is not None and not -0.05 <= ahora - t <= self.p.edad_max_tag:
            self.tags_descartados["vieja"] += 1
            return
        tx, ty = self.p.tag_en_dock
        c, s = math.cos(rel[2]), math.sin(rel[2])
        ex, ey = tx - rel[0], ty - rel[1]
        px, py = c * ex + s * ey, -s * ex + c * ey          # tag en el marco del carrito (medido)
        lejos = math.hypot(px, py)
        if lejos > (2.6 if self.fsm.estado is Estado.NAVEGANDO else tx + self.p.dist_max_tag):
            self.tags_descartados["lejos"] += 1
            return
        self.visto, self.busca_n = (t, px, py), 0
        if lejos <= tx + self.p.dist_max_tag:
            # sin rumbo: quien mira al tag está de frente al dock (th = 0)
            self.lecturas.append((t, (tx - px, ty - py, 0.0), self._odom_en(t) or self.pose_odom))
            del self.lecturas[:-20]

    def _rel_con_rumbo_odom(self, dock: int, rel: Pose, od: Pose) -> Pose:
        """Misma posición del tag vista desde el carrito, con el rumbo de map->odom (o 0 al inicio)."""
        tx, ty = self.p.tag_en_dock
        c, s = math.cos(rel[2]), math.sin(rel[2])
        ex, ey = tx - rel[0], ty - rel[1]
        px, py = c * ex + s * ey, -s * ex + c * ey          # tag en el marco del carrito (medido)
        th = wrap(componer(self.map_odom, od)[2] - pose_dock(dock)[2]) if self.rumbo_fijo else 0.0

        def con(th):
            c, s = math.cos(th), math.sin(th)
            return (tx - (c * px - s * py), ty - (s * px + c * py), th)

        # Primera lectura del tramo: el error de rumbo de /odom (~1 % de cada giro) se acumula
        # vuelta a vuelta. Se mide con la traslación: dirección real del tramo (de la pose de salida
        # a la medida con el tag) contra la que creía /odom. 2 m de recta y ~1 cm de error en la
        # posición del tag dan ~0,3°. Se itera porque la posición medida depende del rumbo.
        if self.rumbo_fijo and self.corregir_rumbo_tramo and self.inicio_tramo is not None:
            sx, sy = self.inicio_tramo[0], self.inicio_tramo[1]
            b = componer(self.map_odom, od)
            if math.hypot(b[0] - sx, b[1] - sy) > 0.8:
                ang_b = math.atan2(b[1] - sy, b[0] - sx)
                # 10 dic: antes se iteraba d = f(d), que DIVERGE (y salía con el signo al revés) si el
                # tag está más lejos que lo recorrido: con el tag a 1 m ya pasaba. f(d) - d es
                # decreciente, así que se busca su cero por bisección.
                lo, hi = -math.radians(15), math.radians(15)
                for _ in range(20):
                    d = (lo + hi) / 2
                    m = componer(pose_dock(dock), con(th + d))
                    if wrap(math.atan2(m[1] - sy, m[0] - sx) - ang_b) > d:
                        lo = d
                    else:
                        hi = d
                self.delta_rumbo = max(-math.radians(10), min(math.radians(10), d))
                self.correcciones_rumbo.append(round(math.degrees(self.delta_rumbo), 2))
                self.corregir_rumbo_tramo = False
        return con(th + self.delta_rumbo)

    def imu(self, t: float, wz: float):
        """Velocidad angular z del giróscopo (rad/s). Integra el rumbo; con el carrito quieto
        (sin orden hace más de 0,5 s) estima el sesgo, que en 25 s de recta sería varios grados."""
        if wz is None or not math.isfinite(wz):
            return
        if self.quieto_desde is not None and t - self.quieto_desde > 0.5:
            self.sesgo += self.p.sesgo_alpha * (wz - self.sesgo)
        if self.t_imu is not None and self.yaw_imu is not None:
            dt = min(max(t - self.t_imu, 0.0), 0.2)
            self.yaw_imu += (wz - self.sesgo) * dt
        elif self.yaw_imu is None:
            self.yaw_imu = 0.0
        self.t_imu = t

    def vigilante(self, motivo: str):
        """Estado del vigilante. Si frena las ruedas, el piloto congela sus relojes como en roja."""
        self.detenido = (motivo or "ok") in PAUSA_PILOTO

    def carrera(self, msg: Optional[dict]):
        if msg:
            self.fase = msg.get("fase")
            self.tanda = msg.get("tanda")
            self.en_tanda = self.p.equipo in msg.get("equipos", [])

    def turno(self, msg: Optional[dict]):
        self.autorizado = contrato.autorizado(msg)
        self.tanda_turno = msg.get("tanda") if msg else None

    @property
    def permiso(self) -> bool:
        """Turno autorizado PARA la tanda en curso. El turno va retenido en el broker: uno viejo de
        otra tanda no puede arrancar ni mover el carrito (problema que Simón vio en V2.4)."""
        return (self.autorizado and self.tanda_turno == self.tanda
                and self.fase in ("carrera", "roja") and self.en_tanda)

    def bandera(self, color: str):
        self.roja = (color or "").strip().lower() == "roja"

    def estacion_estado(self, n: int, msg: Optional[dict]):
        if msg:
            nuevo = msg.get("estado")
            if nuevo != self.estado_estacion.get(n):
                self.cambios_estacion[n] = self.cambios_estacion.get(n, 0) + 1
                # CAMBIANDO es nuestro solo si llega DESPUÉS de nuestra solicitud y el turno (si se
                # conoce) es nuestro: puede estar atendiendo a otro equipo
                if (n == self.dock and nuevo == "CAMBIANDO" and self.fsm.estado is Estado.ESPERANDO
                        and self._turno_propio(n)):
                    self.vio_cambiando = True
            self.estado_estacion[n] = nuevo

    def estacion_turno(self, n: int, msg: Optional[dict]):
        """granprix/estacion/<n>/turno, solo si el ACL del curso deja leerlo al carrito."""
        if msg is not None:
            self.turno_estacion[n] = msg.get("equipo")

    def _turno_propio(self, n: int) -> bool:
        return n not in self.turno_estacion or self.turno_estacion[n] == self.p.equipo

    def estacion_ocupada(self, n: int) -> bool:
        """Hay (o está por haber) otro carrito en la cruz n."""
        if n in self.turno_estacion:
            return self.turno_estacion[n] not in (None, self.p.equipo)
        # sin turno: CAMBIANDO o LISTA = otro carrito en la cruz. ESPERANDO es ambiguo (otro
        # acoplando o la estación esperándonos): ahí solo el lidar lo resolvería
        return self.estado_estacion.get(n) in ("CAMBIANDO", "LISTA")

    def resultado_estacion(self, n: int, msg: Optional[dict]):
        if n == self.dock and contrato.resultado_es_nuestro(msg, self.p.equipo):
            self.resultado = msg

    def orden(self, cmd: str, t: float):
        """Órdenes del tablero. Toda orden salvo 'iniciar' es intervención: la publica el puente."""
        if cmd == "iniciar":
            self.pedido_iniciar = True
        elif cmd == "reset_carrito" and self.fsm.estado is Estado.FALLA:
            self.reintentos = 0
            self.rumbo_fijo = False             # la persona lo deja alineado en la cruz
            self._a_medir(t, Estado.ACOPLANDO, "reset humano")
        elif cmd == "reiniciar_vuelta" and self.fsm.estado not in (Estado.ESPERA, Estado.FIN):
            # botón del tablero (intervención web): la vuelta en curso se descarta y la misma vuelta
            # vuelve a empezar en la próxima parada de E1 (ahí se fija t_inicio). El carrito sigue
            # su recorrido; al llegar a E4 sin t_inicio, la vuelta no se publica.
            self.t_inicio_vuelta = None

    # ================================================================ estado derivado

    @property
    def pose_map(self) -> Optional[Pose]:
        return None if self.pose_odom is None else componer(self.map_odom, self.pose_odom)

    @property
    def estado(self) -> Estado:
        return self.fsm.estado

    def resumen(self) -> dict:
        """Lo que el puente manda en la telemetría y muestra el tablero."""
        pm = self.pose_map
        return {"estado": self.estado.value, "modo": self.modo, "dock": self.dock, "vuelta": self.vuelta,
                "pieza": self.pieza, "cd": round(self.cal.cd, 4), "ca": round(self.cal.ca, 4),
                "reintentos": self.reintentos, "pose": None if pm is None else [round(x, 4) for x in pm],
                "falla": self.motivo_falla or None, "saltos_odom": self.saltos_odom, "cortes_odom": self.cortes_odom, "permiso": self.permiso, "vueltas_meta": self.p.vueltas,
                "tags_descartados": dict(self.tags_descartados),
                "imu": None if self.yaw_imu is None else ("ok" if self.imu_valida else self.motivo_imu)}

    # ================================================================ ciclo

    def paso(self, t: float):
        """Un ciclo de control. Devuelve (v, w, mensajes) con mensajes = [(canal, dict)]:
        canal "solicitud" (va a granprix/estacion/<dock>/solicitud), "evento", "vuelta",
        y los internos "medicion" (dock, rel) y "calibracion" (cd, ca)."""
        msgs: List[tuple] = []
        if self.pose_odom is None:
            return 0.0, 0.0, msgs
        if (self.fsm.estado not in (Estado.ESPERA, Estado.FIN, Estado.FALLA)
                and self.tanda is not None and self.tanda != self.tanda_activa):
            self._falla(t, f"empezó otra tanda ({self.tanda}); la nuestra era {self.tanda_activa}", msgs)
            return 0.0, 0.0, msgs
        if self._pausa(t):
            self._quieto(t, 0.0, 0.0)
            return 0.0, 0.0, msgs
        e = self.fsm.estado
        v = w = 0.0
        if e is Estado.ESPERA:
            if self.pedido_iniciar and self.permiso and self.fase == "carrera":
                self.pedido_iniciar = False
                self.tanda_activa = self.tanda
                self._a_medir(t, Estado.ACOPLANDO, "inicio")
                self.pit = RegistroPit(self.vuelta, self.dock, t)
        elif e is Estado.NAVEGANDO and self._llego_a_cola(t):
            self._a_cola(t, en_cruz=False)
        elif e is Estado.NAVEGANDO and self.p.apuntar:
            v, w = self._navegar(t, msgs)
        elif e is Estado.NAVEGANDO:
            w_giro = self._giro_odom(t)
            if self.giro_sin_odom:
                self.giro_sin_odom = False
                self._falla(t, "giro sin respuesta de /odom (¿se cortó el ESP32?)", msgs)
                w_giro = 0.0
            if w_giro is not None:
                v, w = 0.0, w_giro
            else:
                v, w = perfil(t - self.t_tramo, self.tramo, self.p.v, self.p.w)
                if v > 0.0:
                    w = self._rumbo()
            if t - self.t_tramo >= self.tramo.t_previsto:
                self.pit = RegistroPit(self.vuelta, self.dock, t)
                self.fsm.ir(Estado.ACOPLANDO, t, "fin del lazo abierto", limite=self.p.t_acoplando)
                self.modo, self.t_modo, self.t_usada = "aproximando", t, t
                self.odom_fin_lazo = self.pose_odom
                self.acople.reiniciar()
                v, w = self._acoplando(t, msgs)
        elif e is Estado.EN_COLA:
            self._en_cola(t)
        elif e is Estado.ACOPLANDO:
            v, w = self._acoplando(t, msgs)
        elif e is Estado.ESPERANDO:
            self._esperando(t, msgs)
        elif e is Estado.INTERCAMBIO:
            self._intercambio(t, msgs)
        if self.fsm.estado is Estado.SALIENDO:
            self._salir(t)
        if self.fsm.estado not in (Estado.FALLA, Estado.FIN, Estado.ESPERA) and self.fsm.vencido(t):
            self._falla(t, f"tiempo agotado en {self.fsm.estado.value}", msgs)
        if self.fsm.estado in (Estado.FALLA, Estado.FIN):
            v = w = 0.0
        self._quieto(t, v, w)
        return v, w, msgs

    def _quieto(self, t, v, w):
        if v == 0.0 and w == 0.0:
            if self.quieto_desde is None:
                self.quieto_desde = t
        else:
            self.quieto_desde = None

    def _giro_odom(self, t) -> Optional[float]:
        """w del giro cerrado con /odom, o None si no aplica o ya terminó. Mientras gira, corre
        t_tramo para que el perfil por tiempo no empiece la recta; al terminar, la recta empieza ya."""
        if not self.p.giro_odom or self.giro_hecho or self.yaw_inicio_odom is None:
            return None
        err = wrap(self.yaw_inicio_odom + self.tramo.phi - self.pose_odom[2])
        if abs(err) <= self.p.tol_giro:
            self.giro_hecho = True
            self.t_tramo = t - self.tramo.t_giro
            return None
        if t - self.t_tramo > self.tramo.t_giro - 0.05:
            self.t_tramo = t - (self.tramo.t_giro - 0.05)
        yaw = self.pose_odom[2]
        if self.chequeo_giro is None:
            self.chequeo_giro = (t, yaw)
        elif t - self.chequeo_giro[0] >= self.p.giro_chequeo:
            if abs(wrap(yaw - self.chequeo_giro[1])) < self.p.giro_min_avance:
                self.giro_sin_odom = True
                return 0.0
            self.chequeo_giro = (t, yaw)
        return math.copysign(min(self.p.w, max(self.p.w_giro_min, self.p.kp_giro * abs(err))), err)

    # ---------------------------------------------------------------- apuntar al tag (10 dic)

    def _tag_fresco(self, t) -> Optional[Tuple[float, float]]:
        """(px, py) del tag del dock destino si se vio hace poco."""
        if self.visto is None or t - self.visto[0] > self.p.edad_visto:
            return None
        return self.visto[1], self.visto[2]

    def _pulsar(self, t, err, quieto=0.7) -> float:
        """w para girar `err` en el sitio a pulsos: gira, se queda quieto a que llegue la medición."""
        w, hasta, espera = self.pulso
        if t < hasta:
            return w
        if t < espera or err == 0.0:
            return 0.0
        w = math.copysign(0.35, err)
        hasta = t + min(0.8, max(0.15, abs(err) / 0.35))
        self.pulso = (w, hasta, hasta + quieto)
        return w

    def _recortar(self, w):
        return max(-self.p.w_tag, min(self.p.w_tag, w))

    def _navegar(self, t, msgs):
        visto = self._tag_fresco(t)
        beta = math.atan2(visto[1], visto[0]) if visto else None
        if self.sub == "giro":
            w = self._giro_odom(t)
            if self.giro_sin_odom:
                self.giro_sin_odom = False
                self._falla(t, "giro sin respuesta de /odom (¿se cortó el ESP32?)", msgs)
                return 0.0, 0.0
            if w is not None:
                return 0.0, w
            self.sub, self.t_sub, self.pulso = "apunta", t, (0.0, t, t + 0.8)
            return 0.0, 0.0
        if self.sub == "apunta":
            if t < self.pulso[2]:
                return 0.0, self._pulsar(t, 0.0)
            err = beta if beta is not None else wrap(self.yaw_inicio_odom + self.tramo.phi - self.pose_odom[2])
            if abs(err) > self.p.tol_apuntar and t - self.t_sub < 10.0:
                return 0.0, self._pulsar(t, err)
            self.sub, self.yaw_recta = "recta", self.pose_odom[2] + (beta or 0.0)
            self.t_tramo = t - self.tramo.t_giro
        if visto:
            self.yaw_recta = self.pose_odom[2] + beta
            w = self._recortar(self.p.k_beta_tag * beta)
            llego = visto[0] <= self.p.tag_en_dock[0] + self.p.pre_dock
        else:
            w = max(-self.p.w_rumbo_max, min(self.p.w_rumbo_max,
                    self.p.k_rumbo * wrap(self.yaw_recta - self.pose_odom[2])))
            llego = t - self.t_tramo >= self.tramo.t_previsto
        if llego:
            self.pit = RegistroPit(self.vuelta, self.dock, t)
            self.fsm.ir(Estado.ACOPLANDO, t, "tag a la vista" if visto else "fin del lazo abierto",
                        limite=self.p.t_acoplando)
            self.modo, self.t_modo, self.t_usada, self.busca_n = "aproximando", t, t, 0
            self.odom_fin_lazo = self.pose_odom
            return self._aproximar(t, msgs)
        return self.p.v, w

    def _aproximar(self, t, msgs):
        """Hacia el tag hasta tag_en_dock[0], y centrado en el sitio. Si no se ve, lo busca girando."""
        visto = self._tag_fresco(t)
        if visto is None:
            desde = max(self.t_modo, self.visto[0] if self.visto else self.t_modo)
            if t - desde < 1.0 or t < self.pulso[1]:
                return 0.0, self.pulso[0] if t < self.pulso[1] else 0.0
            if t < self.pulso[2]:
                return 0.0, 0.0
            lado = 1.0 if (self.visto is None or self.visto[2] >= 0) else -1.0
            patron = [lado] * 4 + [-lado] * 8 + [lado] * 4            # ±30° por pulsos de ~8°
            if self.busca_n >= len(patron):
                self.busca_n = 0
                self._reintentar(t, msgs, "no se ve el tag")
                return 0.0, 0.0
            self.busca_n += 1
            return 0.0, self._pulsar(t, patron[self.busca_n - 1] * math.radians(8), quieto=0.8)
        px, py = visto
        ex, beta = px - self.p.tag_en_dock[0], math.atan2(py, px)
        if ex > 0.012:
            return min(self.p.v_acople, max(0.04, 0.8 * ex)), self._recortar(self.p.k_beta_tag * beta)
        if ex < -0.03:
            return -0.05, 0.0
        if t < self.pulso[2] or abs(py) > 0.018:
            return 0.0, self._pulsar(t, beta)
        self.modo, self.t_modo = "midiendo", t
        self.lecturas.clear()
        return 0.0, 0.0

    def _yaw_rumbo(self):
        """(rumbo actual, rumbo al empezar el tramo) de la fuente de la retención: /odom o IMU."""
        if self.p.giro_odom:
            return (None, None) if self.yaw_inicio_odom is None else (self.pose_odom[2], self.yaw_inicio_odom)
        return self.yaw_imu, self.yaw_inicio

    def _rumbo(self) -> float:
        """Corrección de rumbo en la recta: sostiene el rumbo que el tramo pedía (inicio + phi),
        medido con la IMU. Corrige también el error del giro en lazo abierto. Solo usa w: el
        carrito es diferencial. Con k_rumbo = 0 o sin IMU, la recta queda en lazo abierto puro."""
        yaw, yaw0 = self._yaw_rumbo()
        if self.p.k_rumbo <= 0.0 or not self.imu_valida or yaw is None or yaw0 is None:
            return 0.0
        if self.giro_imu is None:                       # primer instante de la recta: el giro terminó
            self.giro_imu = wrap(yaw - yaw0)
            phi = self.tramo.phi_cmd
            # IMU montada al revés, tópico equivocado o giróscopo muerto: el giro medido no se parece
            # al comandado. Corregir con ella llevaría al carrito al lado contrario: se apaga.
            if abs(phi) > math.radians(20) and not 0.7 <= self.giro_imu / phi <= 1.3:
                self.imu_valida = False
                self.motivo_imu = f"giro IMU {math.degrees(self.giro_imu):.0f}° vs comandado {math.degrees(phi):.0f}°"
                self.giro_imu = None
                return 0.0
        err = wrap(yaw0 + self.tramo.phi - yaw)
        return max(-self.p.w_rumbo_max, min(self.p.w_rumbo_max, self.p.k_rumbo * err))

    # ================================================================ estados

    def _a_medir(self, t, estado, motivo):
        if self.fsm.estado is not estado:
            self.fsm.ir(estado, t, motivo, limite=self.p.t_acoplando if estado is Estado.ACOPLANDO else None)
        self.modo, self.t_modo = "midiendo", t
        self.lecturas.clear()

    def _resetear(self, rel, odom_lectura):
        """Pose medida en el mapa, y map->odom corregido para que la pose creída sea esa."""
        medida = componer(pose_dock(self.dock), rel)
        self.map_odom = componer(medida, relativa(odom_lectura, (0.0, 0.0, 0.0)))
        self.rumbo_fijo = True
        self.delta_rumbo = 0.0                  # ya está en map->odom
        return medida

    def _llegada(self, medida, avance_pendiente, msgs, odom_lectura=None):
        """Primera medición de la parada: error de llegada y recalibración con el tramo.

        Si la lectura llegó después de que terminara el lazo abierto, se vuelve hacia atrás con la
        odometría hasta el instante en que terminó: así la recalibración mide solo el tramo
        comandado. (Sin esto, lo que giraba el acople antes de la primera lectura sesgaba ca:
        en la simulación convergía a 0,955 con la escala real en 0,988.)
        """
        if self.pit is None or self.pit.e_pos_antes is not None:
            return
        if odom_lectura is not None and self.odom_fin_lazo is not None:
            desde_fin = relativa(self.odom_fin_lazo, odom_lectura)       # movimiento después del lazo
            medida = componer(medida, relativa(desde_fin, (0.0, 0.0, 0.0)))
        donde_quedaba = componer(medida, (avance_pendiente, 0.0, 0.0))     # si seguía el plan hasta la cruz
        e_pos, e_ang = error_dock(donde_quedaba, self.dock)
        self.pit.e_pos_antes, self.pit.e_ang_antes = e_pos, math.degrees(e_ang)
        if self.inicio_tramo is not None and self.tramo is not None:
            medida_cal = medida
            if self.giro_imu is not None:
                # con la retención de rumbo, el rumbo de llegada ya no depende de ca: ca se aprende
                # del giro que midió la IMU al terminar el giro en lazo abierto
                medida_cal = (medida[0], medida[1], self.inicio_tramo[2] + self.giro_imu)
            self.cal.actualizar(self.inicio_tramo, medida_cal, self.tramo.L_cmd, self.tramo.phi_cmd)
            msgs.append(("calibracion", (self.cal.cd, self.cal.ca)))

    def _acoplando(self, t, msgs):
        if self.p.apuntar and self.modo == "aproximando":
            return self._aproximar(t, msgs)
        if self.modo == "aproximando":
            nuevas = [x for x in self.lecturas if x[0] > self.t_usada]
            if nuevas:
                tl, rel, od = nuevas[-1]
                self.t_usada = tl
                medida = self._resetear(rel, od)
                self._llegada(medida, self.p.pre_dock, msgs, od)
            elif self.t_usada <= self.t_modo:
                if t - self.t_modo > 1.5:
                    self._a_medir(t, Estado.ACOPLANDO, "sin tag en la entrada")  # quieto: a ver si lo ve
                    return 0.0, 0.0
                return 0.04, 0.0          # hasta la primera lectura: recto y despacio, sin girar a ciegas
            rel = relativa(pose_dock(self.dock), self.pose_map)
            if self.acople.terminado(rel) or t - self.t_modo > self.p.t_aproximacion:
                self.modo, self.t_modo = "midiendo", t
                self.lecturas.clear()
                return 0.0, 0.0
            self.acople.ahora = t
            return self.acople.comando(rel)
        # midiendo: quieto, junta lecturas tomadas después de asentarse
        nuevas = [x for x in self.lecturas if x[0] >= self.t_modo + self.p.asentar]
        if len(nuevas) >= self.p.n_lecturas:
            ult = nuevas[-self.p.n_lecturas:]
            self._con_medicion(t, promediar([x[1] for x in ult]), ult[-1][2], msgs)
        elif t - self.t_modo > self.p.asentar + self.p.t_sin_tag:
            self._reintentar(t, msgs, "no se ve el tag")
        return 0.0, 0.0

    def _con_medicion(self, t, rel, odom_lectura, msgs):
        medida = self._resetear(rel, odom_lectura)
        msgs.append(("medicion", (self.dock, rel)))
        e_pos, e_ang = math.hypot(rel[0], rel[1]), rel[2]
        self._llegada(medida, 0.0, msgs)
        if Acople.listo(rel, TOL_POS * self.p.frac_listo, TOL_ANG * self.p.frac_listo):
            if self.dock == 1 and self.t_inicio_vuelta is None:
                self.t_inicio_vuelta = t                                       # la vuelta empieza antes de la solicitud en E1
            if self.pit is not None:
                self.pit.e_pos_despues, self.pit.e_ang_despues = e_pos, math.degrees(e_ang)
            self.solicitud_msg = contrato.solicitud(self.p.equipo, self.dock, *rel, ts=t)
            msgs.append(("solicitud", self.solicitud_msg))
            self.resultado, self.reenviado, self.t_solicitud = None, False, t
            self.vio_cambiando = False
            self.fsm.ir(Estado.ESPERANDO, t, "en tolerancia")
        else:
            self._reintentar(t, msgs, f"fuera de tolerancia: {e_pos * 100:.1f} cm, {math.degrees(e_ang):.1f}°")

    def _reintentar(self, t, msgs, motivo):
        if self.reintentos >= self.p.reintentos:
            self._falla(t, f"sin acople tras {self.reintentos} reintentos ({motivo})", msgs)
            return
        self.reintentos += 1
        if self.pit is not None:
            self.pit.reintentos = self.reintentos
        msgs.append(("evento", contrato.evento_pit(self.p.equipo, self.dock, "reintento", ts=t)))
        if self.fsm.estado is not Estado.ACOPLANDO:
            self.fsm.ir(Estado.ACOPLANDO, t, motivo, limite=self.p.t_acoplando)
        if motivo == "no se ve el tag" and not self.p.apuntar:
            self.modo, self.t_modo = "midiendo", t          # TODO: girar ±10° buscándolo
            self.lecturas.clear()
        else:                                               # misma entrada guiada por el tag
            self.acople.reiniciar()
            self.modo, self.t_modo, self.t_usada = "aproximando", t, t

    def _esperando(self, t, msgs):
        if self.resultado is not None:
            self._intercambio(t, msgs)
            return
        if self.vio_cambiando:
            self.fsm.ir(Estado.INTERCAMBIO, t, "estación cambiando", limite=self.p.t_intercambio)
        elif not self.reenviado and t - self.t_solicitud > self.p.reenvio:
            self.reenviado = True                    # la estación quizá no lo vio: mismo mensaje
            msgs.append(("solicitud", self.solicitud_msg))

    def _intercambio(self, t, msgs):
        r = self.resultado
        if r is None:
            return
        self.resultado = None
        if not r.get("ok"):
            motivo = str(r.get("motivo") or r.get("error") or "").lower()
            de_pose = "pose" in motivo or "toler" in motivo
            if self.vio_cambiando or de_pose or self.no_admitidas >= self.p.no_admitidas_max:
                self._reintentar(t, msgs, "la estación rechazó la solicitud")
            else:
                # sin nuestro CAMBIANDO: la estación no nos admitió (turno de otro equipo o no estaba
                # en ESPERANDO). No es culpa del acople: esperar en la cruz, sin gastar reintentos
                self.no_admitidas += 1
                self._a_cola(t, en_cruz=True)
            return
        if self.fsm.estado is Estado.ESPERANDO:
            self.fsm.ir(Estado.INTERCAMBIO, t, "resultado sin ver CAMBIANDO", limite=self.p.t_intercambio)
        self.pieza = r.get("pieza_dejo")
        self.no_admitidas = 0
        msgs.append(("evento", contrato.evento_pit(self.p.equipo, self.dock, "pit_ok", ts=t)))
        if self.pit is not None:
            self.pit.t_pit, self.pit.cd, self.pit.ca, self.pit.pieza = t - self.pit.llegada, self.cal.cd, self.cal.ca, self.pieza
            self.pits.append(self.pit)
            self.pit = None
        if self.dock == 4:
            if self.t_inicio_vuelta is not None:
                msgs.append(("vuelta", contrato.vuelta(self.p.equipo, self.vuelta, self.t_inicio_vuelta, t, ts=t)))
                self.vuelta += 1
            self.t_inicio_vuelta = None
        self.fsm.ir(Estado.SALIENDO, t, "pit ok")

    def _salir(self, t):
        if self.vuelta > self.p.vueltas:
            self.fsm.ir(Estado.FIN, t, f"{self.p.vueltas} vueltas")
            return
        sig = SIGUIENTE[self.dock]
        self.inicio_tramo = self.pose_map
        self.corregir_rumbo_tramo = not self.p.rumbo_vision
        self.tramo = planear(self.inicio_tramo, sig, self.cal.cd, self.cal.ca, self.p.v, self.p.w,
                             quedar_antes=self.p.pre_dock)
        self.dock, self.t_tramo, self.reintentos, self.no_admitidas = sig, t, 0, 0
        self.yaw_inicio, self.giro_imu = self.yaw_imu, None
        self.yaw_inicio_odom, self.giro_hecho = self.pose_odom[2], not self.p.giro_odom
        self.chequeo_giro = None
        self.lecturas.clear()
        self.visto, self.sub, self.pulso = None, "giro", (0.0, -1.0, -1.0)
        self.fsm.ir(Estado.NAVEGANDO, t, f"hacia E{sig}",
                    limite=1.5 * self.tramo.t_previsto + (14.0 if self.p.apuntar else 2.0))

    # ================================================================ cola (estación compartida)

    def _llego_a_cola(self, t) -> bool:
        """En la recta, a `cola` m o menos de la cruz y la estación ocupada por otro."""
        tn = t - self.t_tramo
        if tn < self.tramo.t_giro or not self.estacion_ocupada(self.dock):
            return False
        falta = max(self.tramo.t_previsto - tn, 0.0) * self.p.v     # m comandados hasta el fin del lazo
        return falta <= self.p.cola - self.p.pre_dock + 1e-9

    def _a_cola(self, t, en_cruz: bool):
        self.cola_desde, self.cola_en_cruz = t, en_cruz
        self.marca_estacion = self.cambios_estacion.get(self.dock, 0)
        if self.fsm.estado is Estado.NAVEGANDO and self.fsm.limite is not None:
            self.nav_restante = self.fsm.limite - self.fsm.en_estado(t)
        donde = "en la cruz" if en_cruz else f"a {self.p.cola * 100:.0f} cm de la cruz"
        self.fsm.ir(Estado.EN_COLA, t, f"E{self.dock} ocupada: espera {donde}")

    def _en_cola(self, t):
        n = self.dock
        if not self.cola_en_cruz:
            if not self.estacion_ocupada(n):                        # se fue: sigue la recta donde estaba
                self.t_tramo += t - self.cola_desde
                self.cola_desde = None
                self.fsm.ir(Estado.NAVEGANDO, t, f"E{n} libre", limite=self.nav_restante)
            return
        # en la cruz: volver a pedir cuando la estación nos espere (cambió a ESPERANDO, o tras un rato)
        cambio = self.cambios_estacion.get(n, 0) > self.marca_estacion
        espera = self.estado_estacion.get(n) in ("ESPERANDO", None) and self._turno_propio(n)
        if espera and (cambio or t - self.cola_desde >= self.p.t_reintentar_cola):
            self.cola_desde = None
            self._a_medir(t, Estado.ACOPLANDO, f"E{n} nos espera")

    def _falla(self, t, motivo, msgs):
        self.motivo_falla = motivo
        if self.fsm.estado is not Estado.FALLA:
            self.fsm.ir(Estado.FALLA, t, motivo)

    def _pausa(self, t) -> bool:
        """Bandera roja, vigilante frenando o sin permiso de Race Control para esta tanda: todo
        quieto y los relojes de los estados congelados. Si el permiso vuelve para la MISMA tanda,
        sigue donde estaba (como tras la roja)."""
        corriendo = self.fsm.estado not in (Estado.ESPERA, Estado.FIN, Estado.FALLA)
        sin_odom = corriendo and self.t_odom is not None and t - self.t_odom > self.p.odom_max
        if sin_odom and self.pausa_desde is None:
            self.cortes_odom += 1
        if self.roja or self.detenido or (corriendo and not self.permiso) or sin_odom:
            if self.pausa_desde is None:
                self.pausa_desde = t
            return True
        if self.pausa_desde is not None:
            dt = t - self.pausa_desde
            self.fsm.t_entrada += dt
            self.t_tramo += dt
            self.t_modo += dt
            self.t_solicitud += dt
            if self.cola_desde is not None:
                self.cola_desde += dt
            self.pausa_desde = None
            if self.chequeo_giro is not None:
                self.chequeo_giro = (self.chequeo_giro[0] + dt, self.chequeo_giro[1])
        return False


def error_llegada(pose_real: Pose, dock: int):
    """(cm, grados) contra la cruz del dock: para pruebas y bitácora."""
    e_pos, e_ang = error_dock(pose_real, dock)
    return e_pos * 100, math.degrees(e_ang)
