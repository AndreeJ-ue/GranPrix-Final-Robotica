import math
import unittest
from carrito.calibracion import Calibrador
from carrito.navegacion import DOCKS, Pose, planificar_tramo
from carrito.ejecutor import Ejecutor


class TestEjecutor(unittest.TestCase):
    def crear(self):
        return Ejecutor(planificar_tramo(DOCKS[1], 2, Calibrador()))

    def test_secuencia(self):
        e = self.crear(); estados = []
        for i in range(600):
            o = e.paso(i/20)
            if not estados or estados[-1] != o.estado:
                estados.append(o.estado)
            self.assertLessEqual(abs(o.v), 0.20)
            self.assertLessEqual(abs(o.w), 0.8)
            self.assertTrue(o.v == 0 or o.w == 0)
        self.assertEqual(estados, ['GIRANDO','PAUSA','AVANZANDO','FIN'])
        self.assertEqual((o.v,o.w), (0,0))

    def test_duraciones(self):
        e = self.crear()
        self.assertAlmostEqual(e.fases[0][1], math.pi)
        self.assertAlmostEqual(e.fases[-1][1], 20)

    def test_compensacion(self):
        e = Ejecutor(planificar_tramo(DOCKS[1],2,Calibrador(cd=.95,ca=.9)))
        self.assertAlmostEqual(e.fases[-1][1], 20/.95)
        self.assertAlmostEqual(e.fases[0][1], math.pi/.9)

    def test_giro_negativo(self):
        e = Ejecutor(planificar_tramo(Pose(.4,.4,math.pi/2),2,Calibrador()))
        self.assertEqual(e.paso(0).w, -.5)

    def test_sensor_perdido(self):
        e = self.crear(); e.paso(0)
        self.assertEqual(e.paso(.05, sensores_ok=False).estado, 'FALLA')
        self.assertEqual(e.paso(.1).v, 0)
        self.assertEqual(e.paso(.1).estado, 'FALLA')

    def test_colision(self):
        e = self.crear(); o = e.paso(0,colision=True)
        self.assertEqual((o.estado,o.v,o.w),('FALLA',0,0))

    def test_mando_concurrente(self):
        e = self.crear(); self.assertEqual(e.paso(0,exclusivo=False).estado,'FALLA')

    def test_reloj(self):
        e = self.crear(); e.paso(0)
        self.assertEqual(e.paso(.5).estado,'FALLA')

    def test_limites(self):
        p = planificar_tramo(DOCKS[1],2,Calibrador())
        for v,w in [(0,.5),(.21,.5),(.1,.81),(.1,float('nan'))]:
            with self.assertRaises(ValueError): Ejecutor(p,v,w)

    def test_plan_vacio(self):
        e = Ejecutor(planificar_tramo(DOCKS[2],2,Calibrador()))
        self.assertEqual(e.paso(0).estado,'FIN')
