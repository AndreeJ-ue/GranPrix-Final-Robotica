"""Orquestador experimental de GranPrix. Demo virtual, sin ROS ni MQTT real.
Los eventos de llegada, medición y resultado deben venir de adaptadores
validados. El reloj es monotónico; vigilar debe invocarse periódicamente.
"""
from dataclasses import dataclass
from math import isfinite, cos, sin, degrees, hypot
from .navegacion import DOCKS, Pose, planificar_tramo, normalizar_angulo, acople_valido, error_acople
from .calibracion import Calibrador
from .ejecutor import Ejecutor
from .acople import Acoplador, Medicion
from .reset_pose import calcular_reset, pose_global
from .comunicacion_mqtt import preparar, solicitud, decodificar
from estacion.estrategia import ROLES, PoseDock
import json

@dataclass(frozen=True)
class Seguridad:
    autorizado: bool = False
    verde: bool = False
    conectado: bool = False
    edad_latido: float = float('inf')
    estop: bool = False

class MaquinaEstados:
    """Una tanda, sin reinicio automático ni órdenes a motores.
    Una vuelta cuenta al retornar a E1 tras cuatro intercambios confirmados.
    La confirmación final en E1 no produce un intercambio número 17.
    """
    def __init__(self, equipo=1):
        if type(equipo) is not int or not 1 <= equipo <= 10:
            raise ValueError('Equipo inválido')
        self.equipo = equipo
        self.estado = 'LISTO'
        self.dock = 1
        self.pieza = None
        self.vueltas = self.paradas = 0
        self.inicio = self.ultimo = self.inicio_pit = self.inicio_tramo = None
        self.motivo = ''
        self.historial = []
        self.calibrador = Calibrador()
        self.map_odom = Pose(0.,0.,0.)
        self.pose_acople = None
        self.medicion_t = None

    def _estado(self, estado, t):
        self.estado = estado
        self.historial.append((t, estado, self.dock, self.vueltas, self.pieza))
        return True

    def _fallar(self, motivo, t):
        if self.estado not in ('FIN','FALLA'):
            self.motivo = motivo
            self._estado('FALLA', t)
        return False

    def vigilar(self, t, s):
        if self.estado in ('FIN','FALLA'):
            return False
        if not isfinite(t) or (self.ultimo is not None and t < self.ultimo):
            return self._fallar('Reloj inválido', self.ultimo or 0.)
        self.ultimo = t
        if (not isinstance(s, Seguridad) or s.estop or s.autorizado is not True
            or s.verde is not True or s.conectado is not True
            or not isfinite(s.edad_latido) or not 0 <= s.edad_latido < 1.5):
            return self._fallar('Seguridad, turno o latido inválido', t)
        if self.inicio is not None and t-self.inicio >= 720:
            return self._fallar('Tiempo de tanda agotado', t)
        if self.inicio_pit is not None and t-self.inicio_pit >= 10:
            return self._fallar('Pit agotó 10 s', t)
        if self.estado == 'NAVEGANDO' and t-self.inicio_tramo >= 45:
            return self._fallar('Tramo agotó tiempo experimental', t)
        return True

    def _evento(self, esperado, t, s):
        if not self.vigilar(t,s): return False
        if self.estado != esperado:
            return self._fallar('Evento fuera de secuencia: '+esperado,t)
        return True

    def iniciar(self,t,s):
        if not self._evento('LISTO',t,s): return False
        self.inicio = self.inicio_pit = t
        return self._estado('ACOPLANDO',t)  # E1 inicia detenido

    def llegada(self,t,s,dock):
        if not self._evento('NAVEGANDO',t,s): return False
        if type(dock) is not int or dock != self.dock:
            return self._fallar('Llegada a estación inesperada',t)
        self.inicio_pit = t
        return self._estado('ACOPLANDO',t)

    def acoplado(self,t,s,medicion,orden):
        if not self._evento('ACOPLANDO',t,s): return False
        if (not isinstance(medicion,Medicion) or medicion.id_tag != self.dock
            or not isfinite(medicion.instante) or not 0 <= t-medicion.instante <= .25
            or not isinstance(medicion.pose,Pose) or not acople_valido(medicion.pose,self.dock)
            or getattr(orden,'estado',None) != 'ACOPLADO'
            or getattr(orden,'v',None) != 0 or getattr(orden,'w',None) != 0
            or not 0 <= getattr(orden,'reintentos',-1) <= 2):
            return self._fallar('Acople no verificado',t)
        self.pose_acople, self.medicion_t = medicion.pose, medicion.instante
        if self.dock == 1 and self.paradas == 4*(self.vueltas+1):
            if self.pieza is not None:
                return self._fallar('Regreso con pieza inesperada',t)
            self.vueltas += 1
            if self.vueltas == 4:
                self.inicio_pit = None
                return self._estado('FIN',t)
        return self._estado('ESPERANDO',t)

    def solicitar(self,t,s):
        if not self._evento('ESPERANDO',t,s): return None
        if t-self.medicion_t > .25:
            self._fallar('Medición de acople caducada',t); return None
        dx,dy,a = error_acople(self.pose_acople,self.dock)
        try:
            req = solicitud(self.equipo,self.dock,PoseDock(dx,dy,degrees(a)),self.pieza)
        except ValueError:
            self._fallar('Solicitud inválida',t); return None
        self._estado('INTERCAMBIO',t)
        return req

    def resultado(self,t,s,dock,m):
        if not self._evento('INTERCAMBIO',t,s): return False
        if (type(dock) is not int or dock != self.dock or not isinstance(m,dict)
            or type(m.get('equipo')) is not int or m['equipo'] != self.equipo
            or m.get('ok') is not True or 'pieza_dejo' not in m
            or m['pieza_dejo'] != ROLES[self.dock][1]
            or type(m.get('t_cambio')) not in (float,int)
            or not isfinite(m['t_cambio']) or not 0 <= m['t_cambio'] <= 10):
            return self._fallar('Resultado rechazado o incoherente',t)
        self.pieza = m['pieza_dejo']; self.paradas += 1
        return self._estado('SALIENDO',t)

    def salir(self,t,s,medicion,odom):
        if not self._evento('SALIENDO',t,s): return False
        if (not isinstance(medicion,Medicion) or medicion.id_tag != self.dock
            or not isfinite(medicion.instante) or not 0 <= t-medicion.instante <= .25
            or not isinstance(medicion.pose,Pose) or not acople_valido(medicion.pose,self.dock)
            or not isinstance(odom,Pose)):
            return self._fallar('Reset sin medición vigente y válida',t)
        self.map_odom = calcular_reset(medicion.pose,odom)
        self.dock = self.dock % 4 + 1
        self.inicio_pit = None; self.inicio_tramo = t
        return self._estado('NAVEGANDO',t)

    @property
    def movimiento_permitido(self):
        # No es un permiso de hardware; vigilar debe evaluarse en cada ciclo.
        return self.estado in ('NAVEGANDO','ACOPLANDO')


def demo(verbose=True, estres=False):
    """Integra módulos en un modelo ideal con escalas fijas y medición perfecta.
    La pose del modelo sustituye exclusivamente al sensor en esta demo.
    MQTT se serializa localmente; no abre broker, no publica ROS.
    """
    m=MaquinaEstados(); s=Seguridad(True,True,True,0.)
    supervisores={}
    for n in DOCKS:
        sup, controles=preparar(n,m.equipo)
        for top,msg in controles: sup.control(top,msg)
        supervisores[n]=sup
    p=DOCKS[1]; odom=p; t=0.; dt=.05 if estres else .01
    cd_real, ca_real=(.99,1.008) if estres else (.998,1.001)
    m.iniciar(t,s)
    def verificar(ok):
        if not ok: raise RuntimeError(m.motivo)
    def mover(p,v,w,dt):
        return Pose(p.x+v*cos(p.theta)*dt,p.y+v*sin(p.theta)*dt,normalizar_angulo(p.theta+w*dt))
    while m.estado not in ('FIN','FALLA'):
        if m.estado=='ACOPLANDO':
            ac=Acoplador(m.dock,t)
            while True:
                verificar(m.vigilar(t,s))
                med=Medicion(p,m.dock,t); o=ac.paso(t,med)
                if o.estado=='FALLA':
                    m._fallar(o.motivo,t)
                    if verbose: print(f'FALLA E{m.dock}: {m.motivo}; {m.vueltas}/4 vueltas, {m.paradas}/16 intercambios')
                    return m,t
                if o.estado=='ACOPLADO': break
                p=mover(p,o.v,o.w,dt); odom=mover(odom,o.v,o.w,dt); t+=dt
            verificar(m.acoplado(t,s,med,o))
            if m.estado=='FIN': break
        if m.estado=='ESPERANDO':
            req=m.solicitar(t,s); verificar(req is not None)
            r=supervisores[m.dock].atender(decodificar(json.dumps(req)))
            # El reloj virtual incluye el tiempo de intercambio supuesto.
            t+=r['t_cambio']; verificar(m.resultado(t,s,m.dock,decodificar(json.dumps(r))))
            if verbose: print(f'Parada {m.paradas:02d} E{m.dock}: pieza={m.pieza or "vacío"}; pit={t-m.inicio_pit:.2f} s virtuales')
            verificar(m.salir(t,s,Medicion(p,m.dock,t),odom))
        if m.estado=='NAVEGANDO':
            plan=planificar_tramo(pose_global(m.map_odom,odom),m.dock,m.calibrador)
            ej=Ejecutor(plan); inicial=p; lcmd=acmd=0.
            while True:
                verificar(m.vigilar(t,s)); o=ej.paso(t)
                if o.estado=='FALLA': raise RuntimeError(ej.motivo)
                if o.estado=='FIN': break
                p=mover(p,o.v*cd_real,o.w*ca_real,dt); odom=mover(odom,o.v,o.w,dt)
                lcmd+=o.v*dt; acmd+=o.w*dt; t+=dt
            # Muestras tomadas ANTES de acople; en el modelo son exactas.
            medido=hypot(p.x-inicial.x,p.y-inicial.y)
            m.calibrador.actualizar_distancia(lcmd,medido)
            m.calibrador.actualizar_giro(acmd,normalizar_angulo(p.theta-inicial.theta))
            verificar(m.llegada(t,s,m.dock))
    if verbose:
        print(f'FIN: {m.vueltas}/4 vueltas virtuales; {m.paradas}/16 intercambios; {t:.2f} s virtuales')
        print(f'Escalas estimadas: cd={m.calibrador.cd:.5f}; ca={m.calibrador.ca:.5f}')
        print('Sin ROS, broker real, cámara ni hardware. No es predicción oficial.')
    return m,t

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--demo',action='store_true',required=True)
    p.add_argument('--estres',action='store_true',help='Escalas con mayor error y ciclo de 20 Hz')
    args=p.parse_args(); demo(estres=args.estres)
