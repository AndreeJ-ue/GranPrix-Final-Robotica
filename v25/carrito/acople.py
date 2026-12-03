"""Núcleo experimental de acople diferencial (sin ROS, sin mover hardware).
Pose global del chasis en metros/radianes, derivada de un tag validado.
El llamador debe verificar la calidad óptica, sincronizar relojes y enviar
ceros al motor cuando no haya una orden vigente. No sustituye al guardián.
"""
from dataclasses import dataclass
from math import atan2, cos, sin, hypot, isfinite, pi, degrees
from .navegacion import Pose, DOCKS, normalizar_angulo


@dataclass(frozen=True)
class Medicion:
    pose: Pose
    id_tag: int
    instante: float  # reloj monotónico local, captura de imagen


@dataclass(frozen=True)
class OrdenAcople:
    estado: str
    v: float = 0.0
    w: float = 0.0
    reintentos: int = 0
    motivo: str = ''


def limitar(x, limite):
    return max(-limite, min(limite, x))


class Acoplador:
    """Máximo dos episodios de corrección; presupuesto parcial del pit.
    Cada actualización requiere medición reciente y del tag esperado.
    Se permite retroceso corto (modelo diferencial); verificar espacio libre
    externamente. Los estados terminales quedan enclavados.
    """
    def __init__(self, destino, inicio, *, presupuesto=4.0, duracion=1.8,
                 dock=None):
        if type(destino) is not int or destino not in DOCKS:
            raise ValueError('Estación inválida')
        if not (isfinite(inicio) and 0 < presupuesto <= 10 and 0 < duracion <= presupuesto):
            raise ValueError('Tiempos inválidos')
        if dock is not None and not isinstance(dock, Pose):
            raise ValueError('Dock inválido')
        self.destino = destino
        self.dock = DOCKS[destino] if dock is None else dock
        self.inicio, self.presupuesto, self.duracion = inicio, presupuesto, duracion
        self.ultimo = inicio
        self.estado = 'MEDIR'
        self.reintentos = 0
        self.intento_t = None
        self.verificar_t = None
        self.ultima_medicion = None
        self.motivo = ''
        self.error_pos = self.error_ang = None

    def paso(self, ahora, medicion, *, seguro=True):
        if self.estado in ('ACOPLADO', 'FALLA'):
            return self._orden(self.estado, motivo=self.motivo)
        if not isfinite(ahora) or not 0 <= ahora-self.ultimo <= .25:
            return self._orden('FALLA', motivo='Reloj o intervalo de control inválido')
        self.ultimo = ahora
        if not seguro:
            return self._orden('FALLA', motivo='Condición de seguridad no satisfecha')
        if ahora-self.inicio >= self.presupuesto:
            return self._orden('FALLA', motivo='Presupuesto de acople agotado')
        if (not isinstance(medicion, Medicion) or not isinstance(medicion.pose, Pose)
            or type(medicion.id_tag) is not int or medicion.id_tag != self.destino
            or not isfinite(medicion.instante) or not 0 <= ahora-medicion.instante <= .25
            or (self.ultima_medicion is not None and medicion.instante < self.ultima_medicion)):
            return self._orden('FALLA', motivo='Tag ausente, incorrecto o medición inválida')
        self.ultima_medicion = medicion.instante
        p, d = medicion.pose, self.dock
        dx, dy = d.x-p.x, d.y-p.y
        rho = hypot(dx,dy)
        yaw = normalizar_angulo(d.theta-p.theta)
        self.error_pos, self.error_ang = rho, abs(yaw)
        if rho <= .04+1e-12 and abs(yaw) <= pi/30+1e-12:
            if self.verificar_t is None:
                self.verificar_t = ahora
            if ahora-self.verificar_t >= .2 and medicion.instante > self.verificar_t:
                return self._orden('ACOPLADO')
            return self._orden('VERIFICANDO')
        self.verificar_t = None
        # El acople fino no es un planificador de recuperación global.
        if rho > .15 or abs(yaw) > pi/3:
            return self._orden('FALLA', motivo='Fuera de la zona de acople experimental')
        if self.intento_t is not None and ahora-self.intento_t >= self.duracion:
            self.intento_t = None
            if self.reintentos >= 2:
                return self._orden('FALLA', motivo='Dos reintentos agotados')
            return self._orden('REMEDIR')  # cero durante al menos un ciclo
        if self.intento_t is None:
            if self.estado == 'REMEDIR' and medicion.instante <= self.ultimo_remedir:
                return self._orden('REMEDIR')
            self.reintentos += 1
            self.intento_t = ahora
        # Si ya está suficientemente cerca, solo corregir orientación.
        if rho <= .04+1e-12:
            return self._orden('CORRIGIENDO', w=limitar(3*yaw,.5))
        rumbo = normalizar_angulo(atan2(dy,dx)-p.theta)
        sentido = 1.
        if abs(rumbo) > pi/2:
            sentido = -1.
            rumbo = normalizar_angulo(rumbo+pi)
        w = limitar(3*rumbo,.5)
        v = sentido*min(.08,2*rho)*max(0.,cos(rumbo)) if abs(rumbo) <= pi/6 else 0.
        return self._orden('CORRIGIENDO',v,w)

    @property
    def ultimo_remedir(self):
        # La orden de parada del ciclo anterior debe preceder a la nueva imagen.
        return self._remedir_t

    def _orden(self, estado, v=0., w=0., motivo=''):
        if estado == 'REMEDIR' and self.estado != 'REMEDIR':
            self._remedir_t = self.ultimo
        self.estado, self.motivo = estado, motivo
        return OrdenAcople(estado, v, w, self.reintentos, motivo)


def demo():
    """Modelo cinemático ideal de un acople, no consume /sim/pose ni ROS."""
    d = DOCKS[2]
    p = Pose(d.x-.08,d.y+.002,d.theta+.12)
    ac = Acoplador(2,0.)
    print('DEMO CINEMÁTICA IDEAL (sin ROS 2, sin cámara real)')
    print(f'Antes: {100*hypot(p.x-d.x,p.y-d.y):.2f} cm; {degrees(abs(p.theta-d.theta)):.2f} grados')
    dt=.05
    for i in range(82):
        t=i*dt
        o=ac.paso(t,Medicion(p,2,t))
        if o.estado in ('ACOPLADO','FALLA'):
            break
        p=Pose(p.x+o.v*cos(p.theta)*dt,p.y+o.v*sin(p.theta)*dt,normalizar_angulo(p.theta+o.w*dt))
    print(f'Después: {100*hypot(p.x-d.x,p.y-d.y):.2f} cm; {degrees(abs(normalizar_angulo(p.theta-d.theta))):.2f} grados')
    print(f'Estado: {o.estado}; reintentos: {o.reintentos}; tiempo: {t:.2f} s')
    print('No incluye tiempo de intercambio de piezas ni dinámica del motor.')


if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--demo', action='store_true', required=True)
    parser.parse_args()
    demo()
