import unittest

from estacion.estacion_virtual import EstacionVirtual
from carrito.comunicacion_mqtt import (
    preparar, solicitud, PoseDock, ROLES
)

class TestEstacionVirtual(unittest.TestCase):

    def test_cuatro_estaciones(self):
        estaciones = {
            n: EstacionVirtual(n) for n in ROLES
        }

        self.assertEqual(len(estaciones), 4)

    def test_inventario_virtual(self):
        estaciones = {
            n: EstacionVirtual(n) for n in ROLES
        }

        for n, e in estaciones.items():
            _, controles = preparar(n, 1)

            for topico, datos in controles:
                e.recibir_control(topico, datos)

        pieza = None

        for vuelta in range(4):
            for n, e in estaciones.items():
                respuesta = e.procesar(
                    solicitud(1, n, PoseDock(0,0,0), pieza)
                )

                self.assertTrue(respuesta["ok"])
                pieza = respuesta["pieza_dejo"]

            self.assertIsNone(pieza)

        for e in estaciones.values():
            self.assertEqual(e.exitos, 4)
            self.assertEqual(e.rechazos, 0)

    def test_sin_autorizacion(self):
        e = EstacionVirtual(1)
        respuesta = e.procesar(
            solicitud(1,1,PoseDock(0,0,0),None)
        )

        self.assertFalse(respuesta["ok"])
        self.assertEqual(e.exitos,0)
        self.assertEqual(e.rechazos,1)

if __name__ == "__main__":
    unittest.main()
