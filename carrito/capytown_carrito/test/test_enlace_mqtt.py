"""El enlace con el broker, con paho-mqtt de verdad y un broker falso que se puede quedar mudo.

Reproduce el fallo del 10 dic: con el broker mudo (colgado, o el Wi-Fi caído sin cerrar la conexión),
la telemetría QoS 0 hacía creer que el enlace seguía bien y el carrito tardaba ~10 s en frenar. La
regla del reto son 1,5 s.
"""
import socket
import threading
import time

import pytest

from capytown_carrito.core.puente import LogicaPuente, SondaEnlace
from capytown_carrito.core.vigilancia import Vigilancia

mqtt = pytest.importorskip("paho.mqtt.client")


class BrokerFalso:
    """Acepta un cliente MQTT 3.1.1 y confirma sus PUBLISH QoS 1, hasta que se pone `mudo`."""

    def __init__(self):
        self.s = socket.socket()
        self.s.bind(("127.0.0.1", 0))
        self.s.listen(1)
        self.puerto = self.s.getsockname()[1]
        self.mudo = False
        self.con = None
        threading.Thread(target=self._atender, daemon=True).start()

    def _leer(self, n):
        datos = b""
        while len(datos) < n:
            parte = self.con.recv(n - len(datos))
            if not parte:
                raise OSError
            datos += parte
        return datos

    def _atender(self):
        try:
            self.con, _ = self.s.accept()
            while True:
                cab = self._leer(1)[0]
                largo, mult = 0, 1
                while True:                                # longitud restante (varint)
                    b = self._leer(1)[0]
                    largo += (b & 0x7F) * mult
                    mult *= 128
                    if not b & 0x80:
                        break
                cuerpo = self._leer(largo)
                tipo, qos = cab >> 4, (cab >> 1) & 3
                if self.mudo:
                    continue                               # lee pero no contesta nada
                if tipo == 1:                              # CONNECT -> CONNACK
                    self.con.sendall(bytes([0x20, 2, 0, 0]))
                elif tipo == 3 and qos == 1:               # PUBLISH QoS 1 -> PUBACK
                    n = int.from_bytes(cuerpo[:2], "big")
                    self.con.sendall(bytes([0x40, 2]) + cuerpo[2 + n:4 + n])
                elif tipo == 12:                           # PINGREQ -> PINGRESP
                    self.con.sendall(bytes([0xD0, 0]))
        except OSError:
            pass

    def cerrar(self):
        for x in (self.con, self.s):
            if x:
                x.close()


class Puente:
    """Lo mismo que hacen los timers de puente_web: sonda 5 Hz, telemetría 4 Hz, latido 10 Hz."""

    def __init__(self, puerto, ack_max):
        self.L, self.S = LogicaPuente(5, ack_max=ack_max), SondaEnlace()
        try:
            self.cl = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="carrito05")
        except AttributeError:
            self.cl = mqtt.Client(client_id="carrito05")
        self.cl.on_connect = lambda *_: self.L.al_conectar(time.time())
        self.cl.on_disconnect = lambda *_: self.L.al_desconectar()
        self.cl.connect("127.0.0.1", puerto, keepalive=5)
        self.cl.loop_start()
        self.t = {"sonda": 0.0, "tel": 0.0, "latido": 0.0}

    def toca(self, que, periodo):
        if time.time() - self.t[que] >= periodo:
            self.t[que] = time.time()
            return True
        return False

    def girar(self, segundos, vigilancia, parar=lambda: False):
        fin = time.time() + segundos
        while time.time() < fin and not parar():
            if self.L.conectado and self.toca("sonda", 0.2):
                t, p, q, r = self.L.sonda(time.time())
                self.S.enviada(self.cl.publish(t, p, qos=q, retain=r))
            if self.L.conectado and self.toca("tel", 0.25):
                t, p, q, r = self.L.telemetria(time.time())
                self.cl.publish(t, p, qos=q, retain=r)
            if self.toca("latido", 0.1):
                if self.S.confirmada():
                    self.L.ack(time.time())
                vigilancia.latido(time.time(), self.L.enlace_ok(time.time()))
            vigilancia.orden_piloto(time.time(), 0.1, 0.0)
            time.sleep(0.01)


def ack_max_del_carrito():
    from pathlib import Path

    import yaml
    ruta = Path(__file__).resolve().parents[1] / "config" / "carrito.yaml"
    return yaml.safe_load(ruta.read_text(encoding="utf-8"))["puente_web"]["ros__parameters"]["ack_max"]


def test_broker_mudo_frena_en_menos_de_1_5_s_aunque_siga_la_telemetria():
    broker = BrokerFalso()
    p, v = Puente(broker.puerto, ack_max_del_carrito()), Vigilancia()
    try:
        p.girar(2.0, v)
        assert v.salida(time.time()) == (0.1, 0.0, None)          # con el broker sano, avanza
        broker.mudo, t0 = True, time.time()
        p.girar(4.0, v, parar=lambda: v.salida(time.time())[2] is not None)
        motivo, dt = v.salida(time.time())[2], time.time() - t0
        assert motivo in ("sin_broker", "enlace_perdido")
        assert dt < 1.5, f"tardó {dt:.2f} s en frenar"
    finally:
        p.cl.loop_stop()
        broker.cerrar()


def test_broker_sano_no_se_confunde_con_un_corte():
    broker = BrokerFalso()
    p, v = Puente(broker.puerto, ack_max_del_carrito()), Vigilancia()
    paradas = []
    try:
        p.girar(5.0, v, parar=lambda: paradas.append(1) if v.enlace_perdido else False)
        assert not paradas and v.salida(time.time())[2] is None
    finally:
        p.cl.loop_stop()
        broker.cerrar()


class Info:
    def __init__(self, r):
        self.r = r

    def is_published(self):
        if isinstance(self.r, Exception):
            raise self.r
        return self.r


def test_sonda_sin_confirmar_no_cuenta_y_se_olvida_al_confirmarse():
    S = SondaEnlace()
    a, b = Info(False), Info(RuntimeError("sin conexión"))
    S.enviada(a), S.enviada(b)
    assert not S.confirmada()
    a.r = True
    assert S.confirmada()
    assert not S.confirmada()                                      # no se cuenta dos veces
