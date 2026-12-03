"""Núcleo de intercambio SIMULADO, sin ROS, MQTT ni control de hardware.
PoseDock usa metros y grados como el documento 02-jetcobot-estacion.md.
El supervisor oficial deberá adaptar estas clases al puerto real del curso.
"""
from dataclasses import dataclass
from math import cos, sin, radians, hypot, isfinite
from types import MappingProxyType
import argparse

ROLES = MappingProxyType({1: (None, 'A'), 2: ('A', 'B'),
                          3: ('B', 'C'), 4: ('C', None)})

@dataclass(frozen=True)
class PoseDock:
    dx: float
    dy: float
    dth: float

@dataclass(frozen=True)
class ResultadoCambio:
    ok: bool
    pieza_dejo: str | None
    t_cambio: float
    error: str | None = None


def validar_pose(pose):
    return (isinstance(pose, PoseDock) and
            all(isfinite(v) for v in (pose.dx, pose.dy, pose.dth)) and
            hypot(pose.dx, pose.dy) <= 0.04 + 1e-12 and
            abs(pose.dth) <= 6.0 + 1e-12)


def centro_cuna(pose, lateral=0.11):
    """Centro de cuna en marco dock: +x adelante, +y izquierda.
    Cuna a la derecha del robot, sin desplazamiento longitudinal supuesto.
    No son coordenadas del brazo; falta T_brazo_dock y altura medida.
    """
    if not validar_pose(pose) or not isfinite(lateral) or lateral <= 0:
        raise ValueError('Pose o geometría inválida')
    a = radians(pose.dth)
    return pose.dx + lateral*sin(a), pose.dy - lateral*cos(a)


class EstrategiaDeCambio:
    """Estrategia de laboratorio. Sólo admite el puerto de simulación."""
    def __init__(self, rol, brazo):
        from .brazo_simulado import BrazoSimulado
        if type(rol) is not int or rol not in ROLES:
            raise ValueError('Rol debe ser 1, 2, 3 o 4')
        if type(brazo) is not BrazoSimulado:
            raise TypeError('Esta versión sólo admite BrazoSimulado')
        self.rol, self.brazo = rol, brazo
        self.en_falla = False

    def cambiar(self, pose, pieza_trae):
        """Sin efectos si la solicitud es inválida. No reintenta fallos parciales."""
        entrada, salida = ROLES[self.rol]
        b = self.brazo
        t0 = b.tiempo
        def fallo(motivo):
            return ResultadoCambio(False, b.cuna, b.tiempo-t0, motivo)
        if self.en_falla:
            return fallo('Estación en falla: requiere conciliación de inventario')
        if not validar_pose(pose):
            return fallo('Pose fuera de tolerancia o inválida')
        if pieza_trae != entrada or b.cuna != entrada or b.pinza is not None:
            return fallo('Pieza de entrada incompatible')
        if entrada is not None and len(b.recepcion) >= b.capacidad:
            return fallo('Bandeja de recepción llena')
        if salida is not None and (not b.almacen or b.almacen[0] != salida):
            return fallo('Pieza de salida no disponible')
        objetivo = centro_cuna(pose)
        try:
            if entrada is not None:
                b.recoger_cuna(entrada, objetivo)
                b.dejar_recepcion()
            if salida is not None:
                b.recoger_almacen(salida)
                b.dejar_cuna(objetivo)
        except RuntimeError as exc:
            self.en_falla = True
            return fallo(str(exc))
        return ResultadoCambio(True, b.cuna, b.tiempo-t0)


def demo():
    from .brazo_simulado import BrazoSimulado
    brazos = {n: BrazoSimulado(almacen=[salida]*4 if salida else [])
              for n, (_, salida) in ROLES.items()}
    estrategias = {n: EstrategiaDeCambio(n, b) for n, b in brazos.items()}
    pieza = None
    total = 0.0
    print('DEMO DE INTERCAMBIO SIMULADO (sin ROS 2 ni brazo físico)')
    for vuelta in range(1,5):
        for n in ROLES:
            b = brazos[n]
            b.cuna = pieza  # simula llegada del carrito a la estación
            r = estrategias[n].cambiar(PoseDock(.01, -.01, 2), pieza)
            if not r.ok:
                raise RuntimeError(r.error)
            print(f'Vuelta {vuelta} E{n}: {pieza or "vacío"} -> {r.pieza_dejo or "vacío"}; {r.t_cambio:.1f} s virtuales; OK')
            pieza = r.pieza_dejo
            total += r.t_cambio
    print(f'16/16 intercambios; tiempo virtual total: {total:.1f} s')
    print('Recepción E2/E3/E4:', [len(brazos[n].recepcion) for n in (2,3,4)])
    print('Los tiempos son supuestos; no demuestran la duración real del pit.')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--demo', action='store_true')
    if parser.parse_args().demo:
        demo()
    else:
        parser.print_help()
