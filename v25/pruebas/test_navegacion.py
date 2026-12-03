import math
import unittest
from carrito.calibracion import Calibrador
from carrito.navegacion import (DOCKS, Pose, siguiente_estacion,
    normalizar_angulo, planificar_tramo, error_acople, acople_valido, giro_alineacion)


class TestNavegacion(unittest.TestCase):
    def test_secuencia(self):
        self.assertEqual([siguiente_estacion(i) for i in range(1, 5)], [2, 3, 4, 1])

    def test_cuatro_tramos(self):
        for i in range(1, 5):
            with self.subTest(estacion=i):
                p = planificar_tramo(DOCKS[i], siguiente_estacion(i), Calibrador())
                self.assertAlmostEqual(p.distancia, 2.0)
                self.assertAlmostEqual(p.giro, math.pi / 2)

    def test_compensacion(self):
        p = planificar_tramo(DOCKS[1], 2, Calibrador(cd=0.95, ca=0.9))
        self.assertAlmostEqual(p.distancia_comandada * 0.95, 2.0)
        self.assertAlmostEqual(p.giro_comandado * 0.9, math.pi / 2)

    def test_angulo_corto(self):
        self.assertAlmostEqual(normalizar_angulo(math.radians(350)), math.radians(-10))
        self.assertAlmostEqual(normalizar_angulo(math.radians(-350)), math.radians(10))
        self.assertAlmostEqual(normalizar_angulo(2 * math.pi), 0)

    def test_pose_desviada(self):
        p = planificar_tramo(Pose(0.4, 0.5, 0), 2, Calibrador())
        self.assertAlmostEqual(p.distancia, math.hypot(2, -0.1))
        self.assertAlmostEqual(p.giro, math.atan2(-0.1, 2))

    def test_destino_alcanzado(self):
        p = planificar_tramo(Pose(2.4, 0.4, 0.7), 2, Calibrador())
        self.assertEqual(p.distancia, 0)
        self.assertEqual(p.giro, 0)
        self.assertAlmostEqual(giro_alineacion(Pose(2.4, 0.4, 0.7), 2, Calibrador()), -0.7)

    def test_acople(self):
        self.assertTrue(acople_valido(Pose(2.44, 0.4, math.radians(6)), 2))
        self.assertFalse(acople_valido(Pose(2.43, 0.43, 0), 2))
        self.assertFalse(acople_valido(Pose(2.4, 0.4, math.radians(7)), 2))
        dx, dy, da = error_acople(Pose(2.4, 2.43, math.pi/2), 3)
        self.assertAlmostEqual(dx, 0.03)
        self.assertAlmostEqual(dy, 0)
        self.assertAlmostEqual(da, 0)

    def test_datos_invalidos(self):
        with self.assertRaises(ValueError):
            Pose(float('nan'), 0, 0)
        with self.assertRaises(ValueError):
            planificar_tramo(DOCKS[1], 5, Calibrador())
        with self.assertRaises(ValueError):
            siguiente_estacion(0)


if __name__ == '__main__':
    unittest.main()
