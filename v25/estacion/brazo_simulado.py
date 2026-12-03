"""Puerto lógico de laboratorio. No contiene comandos para hardware.
Cada operación consume 1 segundo VIRTUAL, sin sleep ni garantías físicas.
"""
class BrazoSimulado:
    def __init__(self, almacen=(), cuna=None, capacidad=4, fallar_en=None):
        self.almacen = list(almacen)
        self.cuna = cuna
        self.capacidad = capacidad
        self.recepcion = []
        self.pinza = None
        self.tiempo = 0.0
        self.operaciones = []
        self.fallar_en = fallar_en
        self.objetivo_cuna = None

    def _paso(self, nombre):
        if self.fallar_en == nombre:
            raise RuntimeError('Fallo simulado: ' + nombre)
        self.operaciones.append(nombre)
        self.tiempo += 1.0

    def recoger_cuna(self, pieza, objetivo):
        if self.pinza is not None or self.cuna != pieza or pieza is None:
            raise RuntimeError('No se puede recoger de cuna')
        self._paso('recoger_cuna')
        self.objetivo_cuna = objetivo
        self.pinza, self.cuna = self.cuna, None

    def dejar_recepcion(self):
        if self.pinza is None or len(self.recepcion) >= self.capacidad:
            raise RuntimeError('No se puede dejar en recepción')
        self._paso('dejar_recepcion')
        self.recepcion.append(self.pinza)
        self.pinza = None

    def recoger_almacen(self, pieza):
        if self.pinza is not None or not self.almacen or self.almacen[0] != pieza:
            raise RuntimeError('No se puede recoger del almacén')
        self._paso('recoger_almacen')
        self.pinza = self.almacen.pop(0)

    def dejar_cuna(self, objetivo):
        if self.pinza is None or self.cuna is not None:
            raise RuntimeError('No se puede dejar en cuna')
        self._paso('dejar_cuna')
        self.objetivo_cuna = objetivo
        self.cuna, self.pinza = self.pinza, None
