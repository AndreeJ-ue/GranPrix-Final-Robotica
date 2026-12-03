import unittest
from math import hypot,pi
from carrito.tanda_vision import TandaVision,Mando,Medida
from carrito.navegacion import Pose,DOCKS

class TestGuiadoV24(unittest.TestCase):
    def preparar(self):
        v=TandaVision(4,estabilizar=True,recalibrar=True,guiado=True)
        v.inicio=0.; v.ultimo=0.; v.preparar(0,DOCKS[1]); v.estado='AVANZANDO'; v.yaw_imu=0.
        return v
    def test_lateral(self):
        v=self.preparar(); v.guia=Pose(1.,.50,0.)
        m=v.mando_recta(); self.assertLess(m.lateral,0); self.assertLessEqual(hypot(m.v,m.lateral),.100001)
        v.guia=Pose(1.,.30,0.); self.assertGreater(v.mando_recta().lateral,0)
    def test_marco_corporal(self):
        v=self.preparar(); v.guia=Pose(1,1,pi/2); v.yaw_imu=pi/2
        v.actualizar_guia(.1,(.10,.02),0.)
        self.assertAlmostEqual(v.guia.x,.998); self.assertAlmostEqual(v.guia.y,1.01)
    def test_sensor_ausente(self):
        v=self.preparar(); self.assertEqual(v.paso(.05,Pose(0,0,0),giro_imu=0.),Mando()); self.assertEqual(v.estado,'FALLA')
        self.assertIn('Velocidad',v.motivo)
    def test_seguridad(self):
        v=self.preparar(); self.assertEqual(v.paso(.05,Pose(0,0,0),seguro=False,giro_imu=0.,velocidad=(0.,0.)),Mando()); self.assertEqual(v.estado,'FALLA')
    def test_zona_visual(self):
        v=self.preparar(); o=Pose(0,0,0); m=Medida(2,Pose(3,1,0),.05,o)
        self.assertEqual(v.paso(.05,o,m,giro_imu=0.,velocidad=(0.,0.)),Mando()); self.assertEqual(v.estado,'FALLA')
    def test_compatibilidad(self):
        self.assertFalse(TandaVision(estabilizar=True,recalibrar=True).guiado)
    def test_referencia_por_tramo(self):
        v=self.preparar(); v.guia=Pose(1.,.7,0.); v.preparar(1.,DOCKS[2]); self.assertEqual(v.guia,DOCKS[2]); self.assertEqual(v.dock,3)
    def test_no_autoriza_sin_tag(self):
        v=self.preparar(); v.guia=Pose(2.39,.4,0.); o=Pose(0,0,0)
        v.paso(.05,o,giro_imu=0.,velocidad=(0.,0.)); self.assertEqual(v.estado,'ALINEANDO'); self.assertEqual(v.paradas,0)
        v.paso(.10,o,giro_imu=0.,velocidad=(0.,0.)); self.assertEqual(v.estado,'MEDIR'); self.assertEqual(v.paradas,0)
