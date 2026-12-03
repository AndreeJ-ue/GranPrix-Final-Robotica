"""Máquina de estados del piloto (sin rclpy). Ver PLAN.md, sección 4."""
from enum import Enum


class Estado(str, Enum):
    ESPERA = "ESPERA"
    NAVEGANDO = "NAVEGANDO"
    EN_COLA = "EN_COLA"          # estación ocupada por otro equipo: quieto antes de la cruz o en ella
    ACOPLANDO = "ACOPLANDO"
    ESPERANDO = "ESPERANDO"
    INTERCAMBIO = "INTERCAMBIO"
    SALIENDO = "SALIENDO"
    FALLA = "FALLA"
    FIN = "FIN"


TRANSICIONES = {
    Estado.ESPERA: {Estado.NAVEGANDO, Estado.ACOPLANDO},
    Estado.NAVEGANDO: {Estado.ACOPLANDO, Estado.EN_COLA, Estado.FALLA},
    Estado.EN_COLA: {Estado.NAVEGANDO, Estado.ACOPLANDO, Estado.FALLA},
    Estado.ACOPLANDO: {Estado.ESPERANDO, Estado.FALLA},
    Estado.ESPERANDO: {Estado.INTERCAMBIO, Estado.ACOPLANDO, Estado.EN_COLA, Estado.FALLA},   # rechazo
    Estado.INTERCAMBIO: {Estado.SALIENDO, Estado.ACOPLANDO, Estado.FALLA},
    Estado.SALIENDO: {Estado.NAVEGANDO, Estado.FIN},
    Estado.FALLA: {Estado.ESPERA, Estado.ACOPLANDO, Estado.NAVEGANDO},   # solo tras un humano
    Estado.FIN: set(),
}

# Límite de cada estado en segundos. NAVEGANDO se fija por tramo (1,5 x previsto).
LIMITE = {
    Estado.ACOPLANDO: 20.0,    # entrada guiada + hasta 2 reintentos. Un pit lento no invalida la vuelta
                               # en Race Control; una FALLA sí cuesta una intervención
    Estado.EN_COLA: 120.0,     # 5 equipos comparten las cruces: esperar no es falla, salvo que no acabe nunca
    Estado.ESPERANDO: 3.0,     # a 1,5 s reenvía la solicitud una vez
    Estado.INTERCAMBIO: 12.0,  # el supervisor del curso tiene su propio límite; esto es por si se calla
}
REINTENTOS_ACOPLE = 2
REENVIOS_SOLICITUD = 1


class TransicionInvalida(RuntimeError):
    pass


class Maquina:
    def __init__(self, t0: float = 0.0):
        self.estado = Estado.ESPERA
        self.t_entrada = t0
        self.limite = None
        self.historial = [(t0, Estado.ESPERA, "inicio")]

    def ir(self, nuevo: Estado, t: float, motivo: str = "", limite: float = None):
        if nuevo not in TRANSICIONES[self.estado]:
            raise TransicionInvalida(f"{self.estado.value} -> {nuevo.value}")
        self.estado, self.t_entrada = nuevo, t
        self.limite = limite if limite is not None else LIMITE.get(nuevo)
        self.historial.append((t, nuevo, motivo))

    def en_estado(self, t: float) -> float:
        return t - self.t_entrada

    def vencido(self, t: float) -> bool:
        return self.limite is not None and self.en_estado(t) > self.limite
