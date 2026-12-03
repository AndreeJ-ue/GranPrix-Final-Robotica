import unittest

from estacion.estacion_virtual import EstacionVirtual
from carrito.comunicacion_mqtt import (
    preparar, solicitud, PoseDock,
    BANDERA, mensaje
)

class TestProteccionEstacionVirtual(unittest.TestCase):

    def preparar_estacion(self):
        e = EstacionVirtual(1)

        _, controles = preparar(1, 1)

        for topico, datos in controles:
            e.recibir_control(topico, datos)

        return e

    def test_duplicado(self):
        e = self.preparar_estacion()

        req = solicitud(
            1, 1, PoseDock(0,0,0), None
        )

        primero = e.procesar(req)
        segundo = e.procesar(req)

        self.assertTrue(primero["ok"])
        self.assertEqual(primero, segundo)
        self.assertEqual(len(e.supervisor.cache), 1)

    def test_bandera_roja(self):
        e = self.preparar_estacion()

        e.recibir_control(
            BANDERA, mensaje(bandera="roja")
        )

        r = e.procesar(
            solicitud(1,1,PoseDock(0,0,0),None)
        )

        self.assertFalse(r["ok"])
        self.assertEqual(len(e.supervisor.cache), 0)

    def test_equipo_ajeno(self):
        e = self.preparar_estacion()

        r = e.procesar(
            solicitud(2,1,PoseDock(0,0,0),None)
        )

        self.assertFalse(r["ok"])
        self.assertEqual(len(e.supervisor.cache), 0)

if __name__ == "__main__":
    unittest.main()
