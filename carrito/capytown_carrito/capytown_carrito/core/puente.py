"""Lógica del puente ROS <-> MQTT, sin rclpy ni cliente MQTT: se prueba con mensajes en bruto.

El nodo `puente_web` solo conecta esto con paho-mqtt y con ROS. Lo que decide vive aquí:

- Qué llega del broker y a qué tópico ROS va (entrante). Lo inválido se descarta y se cuenta.
- Qué sale del piloto y a qué tópico MQTT va (saliente). Solo nuestro equipo y docks 1..4.
- La telemetría a 5 Hz: Race Control nos marca OFFLINE si pasan 3 s sin ella.
- El enlace para el vigilante. Estar "conectado" según la librería no basta: si el broker se
  cuelga, paho tarda varios segundos en notarlo. Por eso el nodo manda una sonda QoS 1 a
  `granprix/eqNN/conexion` varias veces por segundo y el enlace vale solo si el broker la
  confirmó (PUBACK) hace menos de `ack_max`. Así el carrito frena en menos de 1,5 s.
- Las órdenes del tablero: toda acción salvo "iniciar" es una intervención y se publica como
  evento (subtipo "web", o el que se elija al declarar).
"""
import json
import re
from typing import Dict, List, Optional, Tuple

from . import contrato

ORDENES = ("iniciar", "estop", "reanudar", "reset_carrito")
COMANDOS = ORDENES + ("declarar",)

_ESTACION = re.compile(rf"^{contrato.RAIZ}/estacion/([1-4])/(estado|resultado|turno)$")

Ros = Tuple[str, str]                 # (tópico ROS, String.data)
Mqtt = Tuple[str, str, int, bool]     # (tópico, payload, qos, retenido)


def t_conexion(equipo: int) -> str:
    """Sonda del enlace y Last Will. Race Control no lo lee; el usuario carritoNN puede escribirlo."""
    return f"{contrato.RAIZ}/eq{equipo:02d}/conexion"


class LogicaPuente:
    def __init__(self, equipo: int, ack_max: float = 0.6, piloto_max: float = 2.0, leer_turno_estacion: bool = False):
        self.equipo = equipo
        # granprix/estacion/+/turno: el ACL actual del curso NO lo deja leer al carrito. Activar
        # solo si el profe lo habilita (resuelve la ambigüedad de ESPERANDO con 5 equipos)
        self.leer_turno_estacion = leer_turno_estacion
        self.ack_max = ack_max
        self.piloto_max = piloto_max
        self.conectado = False
        self.t_ack: Optional[float] = None
        self.carrera: Optional[dict] = None
        self.bandera = "verde"
        self.turno: Optional[dict] = None
        self.estaciones: Dict[int, str] = {}
        self.resultados: List[dict] = []          # nuestros, con "n"
        self.solicitudes: List[dict] = []
        self.vueltas: List[dict] = []
        self.eventos: List[dict] = []
        self.intervenciones: List[dict] = []
        self.resumen: Optional[dict] = None       # /carrito/estado del piloto
        self.t_resumen: Optional[float] = None
        self.invalidos = 0
        self.recibidos = 0

    # ------------------------------------------------------------ conexión
    def suscripciones(self) -> List[Tuple[str, int]]:
        subs = contrato.suscripciones(self.equipo)
        if self.leer_turno_estacion:
            subs = subs + [(f"{contrato.RAIZ}/estacion/+/turno", 1)]
        return subs

    def will(self) -> Mqtt:
        return t_conexion(self.equipo), contrato.a_json({"v": contrato.V, "ts": 0, "estado": "OFFLINE"}), 1, True

    def al_conectar(self, ahora: float) -> List[Mqtt]:
        self.conectado, self.t_ack = True, ahora
        return [(t_conexion(self.equipo), contrato.a_json({"v": contrato.V, "ts": ahora, "estado": "ONLINE"}), 1, True)]

    def al_desconectar(self):
        self.conectado, self.t_ack = False, None

    def sonda(self, ahora: float) -> Mqtt:
        return t_conexion(self.equipo), contrato.a_json({"v": contrato.V, "ts": ahora, "estado": "ONLINE"}), 1, False

    def ack(self, ahora: float):
        self.t_ack = ahora

    def enlace_ok(self, ahora: float) -> bool:
        return self.conectado and self.t_ack is not None and ahora - self.t_ack <= self.ack_max

    # ------------------------------------------------------------ broker -> ROS
    def entrante(self, topico: str, payload) -> List[Ros]:
        self.recibidos += 1
        msg = contrato.leer(payload)
        if topico == contrato.t_estado_carrera():
            if msg is None or "fase" not in msg:
                return self._invalido()
            self.carrera = msg
            return [("/granprix/estado", json.dumps(msg))]
        if topico == contrato.t_bandera():
            color = (msg or {}).get("bandera") if msg is not None else None
            if color is None:                                  # por si llega como texto plano
                texto = payload.decode() if isinstance(payload, (bytes, bytearray)) else str(payload)
                color = texto.strip().strip('"').lower()
            if color not in ("verde", "roja"):
                return self._invalido()
            self.bandera = color
            return [("/granprix/bandera", color)]
        if topico == contrato.t_turno(self.equipo):
            if msg is None or "autorizado" not in msg:
                return self._invalido()
            self.turno = msg
            return [("/granprix/turno", json.dumps(msg))]
        m = _ESTACION.match(topico)
        if m:
            n, canal = int(m.group(1)), m.group(2)
            if msg is None:
                return self._invalido()
            if canal == "turno":
                if not self.leer_turno_estacion or "equipo" not in msg:
                    return [] if not self.leer_turno_estacion else self._invalido()
                return [("/estacion/turno", json.dumps({"n": n, "msg": msg}))]
            if canal == "estado":
                if msg.get("estado") not in contrato.ESTADOS_ESTACION:
                    return self._invalido()
                self.estaciones[n] = msg["estado"]
                return [("/estacion/estado", json.dumps({"n": n, "msg": msg}))]
            if "ok" not in msg or "equipo" not in msg:
                return self._invalido()
            if not contrato.resultado_es_nuestro(msg, self.equipo):
                return []                                      # resultado de otro equipo
            self.resultados.append({"n": n, **msg})
            return [("/estacion/resultado", json.dumps({"n": n, "msg": msg}))]
        return []                                              # otro tópico de granprix/carrera/#

    def _invalido(self) -> List[Ros]:
        self.invalidos += 1
        return []

    # ------------------------------------------------------------ ROS -> broker
    def saliente(self, canal: str, data: str) -> List[Mqtt]:
        """canal: "solicitud" | "evento" | "vuelta", data: el String JSON que publicó el piloto."""
        try:
            msg = json.loads(data)
        except ValueError:
            return []
        if not isinstance(msg, dict) or msg.get("equipo") != self.equipo:
            return []
        if canal == "solicitud":
            if msg.get("dock") not in (1, 2, 3, 4):
                return []
            self.solicitudes.append(msg)
            topico = contrato.t_estacion(msg["dock"], "solicitud")
        elif canal in ("evento", "vuelta"):
            (self.eventos if canal == "evento" else self.vueltas).append(msg)
            topico = contrato.t_carrito(self.equipo, canal)
        else:
            return []
        return [(topico, contrato.a_json(msg), contrato.QOS[canal], False)]

    def estado_piloto(self, data: str, ahora: float):
        try:
            self.resumen, self.t_resumen = json.loads(data), ahora
        except ValueError:
            pass

    def piloto_vivo(self, ahora: float) -> bool:
        return self.t_resumen is not None and ahora - self.t_resumen <= self.piloto_max

    def telemetria(self, ahora: float, bateria: Optional[float] = None, velocidad: Optional[float] = None) -> Mqtt:
        r = self.resumen if self.piloto_vivo(ahora) else None
        pose = (r or {}).get("pose")
        extra = {}
        if r:
            extra = {k: r.get(k) for k in ("estado", "dock", "vuelta", "cd", "ca", "reintentos")}
        msg = contrato.telemetria(self.equipo, *(pose or (None, None, None)), bateria=bateria,
                                  velocidad=velocidad, ts=ahora, piloto=r is not None, **extra)
        return contrato.t_carrito(self.equipo, "telemetria"), contrato.a_json(msg), contrato.QOS["telemetria"], False

    # ------------------------------------------------------------ tablero
    def comando(self, cmd: str, ahora: float, subtipo: str = "web") -> Tuple[List[Ros], List[Mqtt]]:
        """Orden del tablero. Devuelve (a /granprix/orden, al broker). ValueError si no existe."""
        if cmd not in COMANDOS:
            raise ValueError(f"comando {cmd!r} desconocido (válidos: {', '.join(COMANDOS)})")
        ros: List[Ros] = []
        if cmd in ORDENES:
            ros.append(("/granprix/orden", json.dumps({"cmd": cmd})))
        if cmd == "iniciar":
            return ros, []
        ev = contrato.intervencion(self.equipo, subtipo if cmd == "declarar" else "web", declarada=True, ts=ahora)
        self.intervenciones.append({**ev, "cmd": cmd})
        return ros, [(contrato.t_carrito(self.equipo, "evento"), contrato.a_json(ev), contrato.QOS["evento"], False)]

    def tablero(self, ahora: float) -> dict:
        c = self.carrera or {}
        return {
            "equipo": self.equipo, "ts": ahora,
            "enlace": self.enlace_ok(ahora), "conectado": self.conectado,
            "tanda": c.get("tanda"), "fase": c.get("fase"), "en_tanda": self.equipo in c.get("equipos", []),
            "t_carrera": c.get("t_carrera"), "bandera": self.bandera,
            "autorizado": contrato.autorizado(self.turno),
            "estaciones": {str(n): e for n, e in sorted(self.estaciones.items())},
            "carrito": self.resumen if self.piloto_vivo(ahora) else None,
            "solicitudes": self.solicitudes[-8:], "resultados": self.resultados[-8:],
            "vueltas": self.vueltas, "intervenciones": self.intervenciones,
            "mensajes": {"recibidos": self.recibidos, "invalidos": self.invalidos},
        }
