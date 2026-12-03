"""Supervisor de presencia de laboratorio: solo observación, sin control físico."""
import json
import math
import threading
import time

ESTACIONES = (1, 2, 3, 4)


class SupervisorVirtual:
    def __init__(self, limite=3.0, reloj=time.monotonic):
        self.latidos = {}
        self.limite = limite
        self.reloj = reloj
        self._lock = threading.RLock()
        self._conectado = False

    def conexion(self, conectado):
        with self._lock:
            self._conectado = bool(conectado)
            self.latidos.clear()

    def recibir(self, estacion, tiempo, estado="LIBRE"):
        if type(estacion) is not int or estacion not in ESTACIONES:
            return False
        if not isinstance(estado, str) or not estado or len(estado) > 40:
            return False
        if not isinstance(tiempo, (int, float)) or not math.isfinite(tiempo):
            return False
        with self._lock:
            self.latidos[estacion] = (estado, tiempo)
        return True

    def mensaje_mqtt(self, topico, payload, retenido=False):
        """No aceptar presencia LIBRE antigua de una suscripción retenida."""
        try:
            partes = topico.split('/')
            if len(partes) != 4 or partes[:2] != ['granprix', 'estacion'] or partes[3] != 'estado':
                return False
            n = int(partes[2])
            datos = json.loads(payload)
            if not isinstance(datos, dict) or datos.get('v') != 1:
                return False
            estado = datos['estado']
            if retenido and estado != 'OFFLINE':
                return False
            with self._lock:
                if not self._conectado:
                    return False
                return self.recibir(n, self.reloj(), estado)
        except (ValueError, TypeError, KeyError, UnicodeError):
            return False

    def estado(self, estacion, tiempo):
        with self._lock:
            dato = self.latidos.get(estacion)
            if dato is None or not 0 <= tiempo - dato[1] < self.limite:
                return 'OFFLINE'
            return dato[0]

    def disponible(self, tiempo):
        with self._lock:
            return all(self.estado(e, tiempo) == 'LIBRE' for e in ESTACIONES)

    def resumen(self):
        with self._lock:
            ahora = self.reloj()
            estados = {str(e): self.estado(e, ahora) for e in ESTACIONES}
            return {'modo': 'simulacion_solo_lectura', 'mqtt_conectado': self._conectado,
                    'estaciones': estados, 'todas_libres': self._conectado and all(s == 'LIBRE' for s in estados.values()),
                    'limite_segundos': self.limite}


if __name__ == '__main__':
    supervisor = SupervisorVirtual()
    for e in ESTACIONES:
        supervisor.recibir(e, 0)
    assert supervisor.disponible(1)
    print('1. Comunicacion normal: OK')
    assert not supervisor.disponible(4)
    print('2. Perdida de comunicacion: OK')
    for e in ESTACIONES:
        supervisor.recibir(e, 5)
    assert supervisor.disponible(6)
    print('3. Recuperacion virtual: OK')
    print('WATCHDOG SIMULADO: 3/3 OK')
