"""Modelo de inventarios exclusivamente offline."""
from collections import Counter

ROLES = {
    "E1": (None, "A"),
    "E2": ("A", "B"),
    "E3": ("B", "C"),
    "E4": ("C", None),
}

class InventarioVirtual:
    def __init__(self, estacion, piezas):
        self.estacion = estacion
        self.disponibles = Counter(piezas)
        self.recibidas = Counter()
        self.historial = {}

    def intercambiar(self, identificador, pieza):
        if identificador in self.historial:
            entrada, resultado = self.historial[identificador]

            if entrada != pieza:
                return {"ok": False, "error": "ID_EN_CONFLICTO"}

            return dict(resultado)

        entrada, salida = ROLES[self.estacion]

        if pieza != entrada:
            return {"ok": False, "error": "PIEZA_INCORRECTA"}

        if salida is not None and self.disponibles[salida] <= 0:
            return {"ok": False, "error": "SIN_INVENTARIO"}

        if entrada is not None:
            self.recibidas[entrada] += 1

        if salida is not None:
            self.disponibles[salida] -= 1

        resultado = {
            "ok": True,
            "pieza_dejo": salida,
            "modo": "SIMULACION_OFFLINE"
        }

        self.historial[identificador] = (pieza, dict(resultado))
        return resultado
