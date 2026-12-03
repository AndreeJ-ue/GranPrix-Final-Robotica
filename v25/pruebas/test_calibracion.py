import math
import unittest
from carrito.calibracion import Calibrador


class TestCalibracion(unittest.TestCase):
    def test_distancia(self):
        c = Calibrador()
        self.assertTrue(c.actualizar_distancia(2.0, 1.9))
        self.assertAlmostEqual(c.cd, 0.9825)
        self.assertAlmostEqual(c.distancia_comandada(2), 2 / 0.9825)

    def test_giro(self):
        c = Calibrador()
        self.assertTrue(c.actualizar_giro(math.pi / 2, math.radians(85)))
        self.assertAlmostEqual(c.ca, 1 + 0.35 * (85 / 90 - 1))
        self.assertGreater(c.giro_comandado(math.pi / 2), math.pi / 2)

    def test_giro_negativo(self):
        c = Calibrador()
        self.assertTrue(c.actualizar_giro(-1.0, -0.9))
        self.assertAlmostEqual(c.ca, 0.97)

    def test_paso_limitado(self):
        c = Calibrador()
        c.actualizar_distancia(2, 1.2)
        self.assertAlmostEqual(c.cd, 0.97)

    def test_mediciones_invalidas(self):
        c = Calibrador()
        for orden, medida in [(0, 1), (0.01, 0.01), (2, -2), (2, 10), (2, float('nan'))]:
            self.assertFalse(c.actualizar_distancia(orden, medida))
        self.assertEqual(c.cd, 1.0)

    def test_convergencia(self):
        c = Calibrador()
        for _ in range(20):
            orden = c.distancia_comandada(2)
            c.actualizar_distancia(orden, orden * 0.95)
        self.assertAlmostEqual(c.cd, 0.95, places=4)
        self.assertAlmostEqual(c.distancia_comandada(2) * 0.95, 2, places=4)


if __name__ == '__main__':
    unittest.main()
