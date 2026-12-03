"""Contrato MQTT del curso, del lado del carrito (sin rclpy ni pydantic).

Fuente: repo del curso GranPrix (github.com/codeplai/GranPrix), docs/arquitectura/00-contrato-mqtt.md
y pc-race/contrato/modelos.py. Aquí solo se arman y se leen diccionarios: el contrato del curso
usa pydantic 2 y StrEnum (Python 3.11+), y ROS 2 Humble trae Python 3.10. Las pruebas validan
estos mensajes contra los modelos del curso en la laptop (test_contrato.py).

Reglas del contrato:
  - todo mensaje lleva "v" (versión, hoy 1) y "ts" (segundos Unix, reloj NTP de Race Control);
  - unidades: dx, dy en metros; dth en GRADOS; tiempos en segundos;
  - campos desconocidos se ignoran, así que agregar uno opcional no rompe nada.
"""
import json
import math
import time

V = 1
RAIZ = "granprix"
BROKER = ("192.168.50.10", 1883)
ENLACE_MAX = 1.5        # s sin broker -> el carrito se detiene (regla del reto)
LATIDO_RACE = 3.0       # s sin publicar -> Race Control nos marca OFFLINE

FASES = ("pendiente", "calentamiento", "carrera", "roja", "fin")
FASES_PIT_CUENTA = ("carrera", "roja")          # Race Control solo cuenta pits y vueltas aquí
ESTADOS_ESTACION = ("LIBRE", "ESPERANDO", "CAMBIANDO", "LISTA", "OFFLINE")
SUBTIPOS_INTERVENCION = ("fisica", "web", "teleoperacion", "software")
PIEZA_TRAE = {1: None, 2: "A", 3: "B", 4: "C"}  # lo que el carrito lleva al llegar a cada estación


# ------------------------------------------------------------------ tópicos

def t_estado_carrera():
    return f"{RAIZ}/carrera/estado"           # retenido: tanda, fase, equipos, t_carrera


def t_bandera():
    return f"{RAIZ}/carrera/bandera"          # verde | roja


def t_turno(equipo: int):
    return f"{RAIZ}/eq{equipo:02d}/turno"     # retenido: autorizado


def t_carrito(equipo: int, canal: str):
    assert canal in ("telemetria", "evento", "vuelta")
    return f"{RAIZ}/eq{equipo:02d}/{canal}"


def t_estacion(n: int, canal: str):
    assert canal in ("solicitud", "estado", "resultado", "turno")
    return f"{RAIZ}/estacion/{n}/{canal}"


def suscripciones(equipo: int):
    """Lo que el usuario carritoNN puede leer, según la tabla de seguridad del contrato."""
    return [(f"{RAIZ}/carrera/#", 1), (t_turno(equipo), 1),
            (f"{RAIZ}/estacion/+/estado", 1), (f"{RAIZ}/estacion/+/resultado", 1)]


QOS = {"telemetria": 0, "evento": 1, "vuelta": 1, "solicitud": 1}


# ------------------------------------------------------------- mensajes que publica

def _msg(ts=None, **campos):
    return {"v": V, "ts": time.time() if ts is None else ts, **campos}


def solicitud(equipo, dock, dx, dy, dth_rad, ts=None):
    """Pose del carrito en el marco del dock. Recibe dth en radianes y lo manda en grados."""
    return _msg(ts, equipo=equipo, dock=dock,
                pose={"dx": round(dx, 4), "dy": round(dy, 4), "dth": round(math.degrees(dth_rad), 2)},
                pieza_trae=PIEZA_TRAE[dock])


def telemetria(equipo, x=None, y=None, th_rad=None, bateria=None, velocidad=None, ts=None, **extra):
    """Hasta 5 Hz. El contenido de "pose" es libre en el contrato; mandamos x, y en m y th en grados.
    `extra` (vuelta, estado, cd, ca, ...) va como campos opcionales: Race Control los ignora."""
    pose = None if x is None else {"x": round(x, 4), "y": round(y, 4), "th": round(math.degrees(th_rad), 2)}
    return _msg(ts, equipo=equipo, pose=pose, bateria=bateria, velocidad=velocidad, **extra)


def intervencion(equipo, subtipo, declarada=True, ts=None):
    """Toda acción humana. Las del tablero web salen solas con subtipo "web"."""
    if subtipo not in SUBTIPOS_INTERVENCION:
        raise ValueError(f"subtipo {subtipo!r} no está en el contrato")
    return _msg(ts, equipo=equipo, tipo="intervencion", subtipo=subtipo, declarada=declarada)


def evento_pit(equipo, estacion, tipo, ts=None):
    """tipo: "pit_ok" o "reintento". Informativo: el pit lo cierra el resultado de la estación."""
    if tipo not in ("pit_ok", "reintento"):
        raise ValueError(tipo)
    return _msg(ts, equipo=equipo, tipo=tipo, estacion=estacion)


def vuelta(equipo, numero, t_inicio, t_fin, ts=None):
    """Una vuelta es válida si entre t_inicio y t_fin (±1 s) hay pits ok en E1, E2, E3, E4 en orden.
    t_inicio: justo antes de la solicitud en E1. t_fin: al recibir el resultado ok de E4."""
    return _msg(ts, equipo=equipo, numero=numero, t_inicio=t_inicio, t_fin=t_fin,
                estaciones=[1, 2, 3, 4])


def a_json(mensaje: dict) -> str:
    return json.dumps(mensaje, separators=(",", ":"))


# ------------------------------------------------------------- mensajes que recibe

def leer(payload):
    """JSON del broker a dict. Mensaje inválido -> None (se descarta y se cuenta, nunca se cae)."""
    try:
        texto = payload.decode("utf-8") if isinstance(payload, (bytes, bytearray)) else payload
        texto = texto.strip()
        if texto.strip('"') in ESTADOS_ESTACION:       # el Last Will puede venir como texto plano
            return {"estado": texto.strip('"')}
        msg = json.loads(texto)
        return msg if isinstance(msg, dict) and msg.get("v", V) == V else None
    except (ValueError, UnicodeDecodeError):
        return None


def autorizado(msg_turno) -> bool:
    return bool(msg_turno and msg_turno.get("autorizado"))


def en_carrera(msg_estado, equipo: int) -> bool:
    """La carrera cuenta para nosotros: fase carrera y somos de la tanda."""
    return bool(msg_estado) and msg_estado.get("fase") == "carrera" and equipo in msg_estado.get("equipos", [])


def resultado_es_nuestro(msg_resultado, equipo: int) -> bool:
    return bool(msg_resultado) and msg_resultado.get("equipo") == equipo
