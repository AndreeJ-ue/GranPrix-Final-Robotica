"""Contrato v1 del ZIP GranPrix y laboratorio local MQTT; sin mando físico."""
import argparse
import json
import math
import queue
import time

from estacion.estrategia import EstrategiaDeCambio, PoseDock, ROLES, validar_pose
from estacion.brazo_simulado import BrazoSimulado

RAIZ = 'granprix'
ESTADO = RAIZ + '/carrera/estado'
BANDERA = RAIZ + '/carrera/bandera'


def equipo_valido(n):
    return type(n) is int and 1 <= n <= 10


def estacion_topico(n, canal):
    if type(n) is not int or n not in ROLES or canal not in ('turno','estado','solicitud','resultado'):
        raise ValueError('Estación o canal inválido')
    return f'{RAIZ}/estacion/{n}/{canal}'


def carrito_topico(n, canal):
    if not equipo_valido(n) or canal not in ('turno','telemetria','evento','vuelta'):
        raise ValueError('Equipo o canal inválido')
    return f'{RAIZ}/eq{n:02d}/{canal}'


def mensaje(**campos):
    return dict(v=1, ts=time.time(), **campos)


def numero(v):
    return type(v) in (int,float) and math.isfinite(v)


def decodificar(payload):
    m = json.loads(payload)
    if not isinstance(m, dict) or type(m.get('v',1)) is not int or m.get('v',1) != 1 or not numero(m.get('ts')):
        raise ValueError('Cabecera inválida')
    return m


def solicitud(equipo, dock, pose, pieza):
    if not equipo_valido(equipo) or type(dock) is not int or dock not in ROLES or not validar_pose(pose) or pieza != ROLES[dock][0]:
        raise ValueError('Solicitud inválida')
    return mensaje(equipo=equipo, dock=dock, pose=dict(dx=pose.dx,dy=pose.dy,dth=pose.dth), pieza_trae=pieza)


class SupervisorSimulado:
    """Doble local del supervisor del curso. No usar en la red oficial.
    Caché QoS 1 por equipo y ts dentro de una sesión; no persistente.
    """
    def __init__(self, dock):
        if type(dock) is not int or dock not in ROLES:
            raise ValueError('Dock inválido')
        self.dock = dock
        entrada, salida = ROLES[dock]
        self.brazo = BrazoSimulado(almacen=[salida]*4 if salida else [])
        self.estrategia = EstrategiaDeCambio(dock,self.brazo)
        self.turno = None
        self.fase = None
        self.verde = False
        self.cache = {}

    def control(self, topico, m):
        if topico == ESTADO:
            self.fase = m.get('fase')
            if self.fase != 'carrera':
                self.verde = False
        elif topico == BANDERA:
            self.verde = m.get('bandera') == 'verde'
        elif topico == estacion_topico(self.dock,'turno'):
            self.turno = m.get('equipo') if equipo_valido(m.get('equipo')) else None

    def atender(self, m):
        equipo = m.get('equipo')
        if not equipo_valido(equipo) or not numero(m.get('ts')):
            raise ValueError('No se puede identificar la solicitud')
        def rechazo():
            return mensaje(equipo=equipo,ok=False,pieza_dejo=None,t_cambio=0.0)
        if not self.verde or self.fase != 'carrera' or equipo != self.turno:
            return rechazo()
        p = m.get('pose')
        if type(m.get('dock')) is not int or m['dock'] != self.dock or not isinstance(p,dict) or not all(numero(p.get(k)) for k in ('dx','dy','dth')):
            return rechazo()
        pose = PoseDock(p['dx'],p['dy'],p['dth'])
        if not validar_pose(pose) or m.get('pieza_trae') != ROLES[self.dock][0]:
            return rechazo()
        key = (equipo,m['ts'])
        fingerprint = json.dumps(m,sort_keys=True,allow_nan=False)
        if key in self.cache:
            anterior, resultado = self.cache[key]
            return dict(resultado) if anterior == fingerprint else rechazo()
        # La llegada del carrito y su carga son supuestos exclusivos del modelo virtual.
        self.brazo.cuna = m.get('pieza_trae')
        r = self.estrategia.cambiar(pose,m.get('pieza_trae'))
        resultado = mensaje(equipo=equipo,ok=r.ok,pieza_dejo=r.pieza_dejo,t_cambio=r.t_cambio)
        self.cache[key] = (fingerprint,dict(resultado))
        return resultado


def preparar(dock=2,equipo=1):
    s = SupervisorSimulado(dock)
    controles = [(ESTADO,mensaje(tanda='laboratorio',fase='carrera',equipos=[equipo],t_carrera=0.0)),
                 (estacion_topico(dock,'turno'),mensaje(equipo=equipo)),
                 (BANDERA,mensaje(bandera='verde'))]
    return s, controles


def demo():
    s, controles = preparar()
    for t,m in controles:
        s.control(t,decodificar(json.dumps(m)))
    req = solicitud(1,2,PoseDock(.01,-.01,2),'A')
    r = s.atender(decodificar(json.dumps(req)))
    print('DEMO LOCAL SIN BROKER: serialización JSON y estrategia simulada')
    print(estacion_topico(2,'solicitud'),json.dumps(req))
    print(estacion_topico(2,'resultado'),json.dumps(r))
    assert r['ok'] and r['pieza_dejo']=='B'
    print('OK: A -> B; sin hardware')


class ClienteLocal:
    """Paho MQTT 2.x; solamente laboratorio loopback:18883."""
    def __init__(self,nombre,subs=()):
        import paho.mqtt.client as mqtt
        self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id=nombre,protocol=mqtt.MQTTv311)
        self.q = queue.Queue()
        self.ready = queue.Queue()
        self.ack = queue.Queue()
        self.c.on_connect = lambda c,u,f,rc,p: self.ready.put(rc)
        self.c.on_subscribe = lambda c,u,mid,codes,p: self.ack.put((mid,codes))
        self.c.on_message = lambda c,u,m: self.q.put((m.topic,m.payload))
        self.c.connect('127.0.0.1',18883,keepalive=10)
        self.c.loop_start()
        try:
            if self.ready.get(timeout=5).is_failure:
                raise RuntimeError('Broker rechazó la conexión')
            for t in subs:
                rc,mid = self.c.subscribe(t,qos=1)
                got,codes = self.ack.get(timeout=5)
                if rc != 0 or got != mid or any(x.is_failure for x in codes):
                    raise RuntimeError('Suscripción rechazada')
        except BaseException:
            self.c.disconnect(); self.c.loop_stop(); raise

    def enviar(self,t,m,qos=1,retain=False):
        info = self.c.publish(t,json.dumps(m,allow_nan=False),qos=qos,retain=retain)
        info.wait_for_publish(timeout=5)
        if not info.is_published():
            raise RuntimeError('Publicación sin confirmación')

    def recibir(self,topico):
        t,p = self.q.get(timeout=5)
        if t != topico:
            raise RuntimeError(f'Tópico inesperado: {t}')
        return decodificar(p)

    def cerrar(self):
        self.c.disconnect(); self.c.loop_stop()


def demo_mqtt():
    """Tres clientes reales; no se conecta a Race Control oficial."""
    import uuid
    token = uuid.uuid4().hex[:10]
    dock,equipo = 2,1
    s,controles = preparar(dock,equipo)
    req_t = estacion_topico(dock,'solicitud')
    res_t = estacion_topico(dock,'resultado')
    clientes=[]
    try:
        race = ClienteLocal('race-demo-'+token); clientes.append(race)
        est = ClienteLocal('est-demo-'+token,[t for t,_ in controles]+[req_t]); clientes.append(est)
        car = ClienteLocal('car-demo-'+token,[carrito_topico(equipo,'turno'),res_t]); clientes.append(car)
        for t,m in controles:
            race.enviar(t,m)
            s.control(t,est.recibir(t))
        turno_t = carrito_topico(equipo,'turno')
        race.enviar(turno_t,mensaje(autorizado=True,tanda='laboratorio'))
        if car.recibir(turno_t).get('autorizado') is not True:
            raise RuntimeError('Sin turno')
        req = solicitud(equipo,dock,PoseDock(.01,-.01,2),'A')
        car.enviar(req_t,req)
        print('Carrito ->',req_t,json.dumps(req))
        est.enviar(res_t,s.atender(est.recibir(req_t)))
        r = car.recibir(res_t)
        print('Estación ->',res_t,json.dumps(r))
        if not r['ok'] or r['equipo'] != equipo or r['pieza_dejo'] != 'B':
            raise RuntimeError('Intercambio no confirmado')
        print('OK MQTT: E2 A -> B; 3 clientes; broker local; sin hardware')
    finally:
        for c in reversed(clientes): c.cerrar()


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--demo',action='store_true')
    g.add_argument('--mqtt',action='store_true')
    a=p.parse_args()
    if a.demo: demo()
    else: demo_mqtt()
