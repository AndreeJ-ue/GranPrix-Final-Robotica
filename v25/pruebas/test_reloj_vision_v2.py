import unittest
from carrito.tanda_vision import TandaVision, Mando, Medida
from carrito.navegacion import Pose, DOCKS

class TestRelojVisionV2(unittest.TestCase):
    def setUp(self):
        self.v=TandaVision(estabilizar=True)
        self.o=Pose(0,0,0)
        self.assertEqual(self.v.paso(100.,self.o),Mando())
    def medida(self,t):
        return Medida(1,DOCKS[1],t,self.o)
    def test_retraso_arranque_quieto(self):
        self.assertEqual(self.v.paso(100.4,self.o,self.medida(100.4)),Mando())
        self.assertEqual(self.v.estado,'CORRIGIENDO')
        self.assertEqual(self.v.pit_t,100.)
    def test_retraso_arranque_sin_tag(self):
        self.assertEqual(self.v.paso(100.4,self.o),Mando())
        self.assertEqual(self.v.estado,'MEDIR')
        self.assertEqual(self.v.pit_t,100.)
    def test_retraso_no_extiende_plazo(self):
        self.assertEqual(self.v.paso(101.1,self.o,self.medida(101.1)),Mando())
        self.assertEqual(self.v.estado,'FALLA')
    def test_reloj_retrocede(self):
        self.assertEqual(self.v.paso(99.99,self.o),Mando())
        self.assertEqual(self.v.estado,'FALLA')
        self.assertIn('dt=-',self.v.motivo)
    def test_retraso_no_permitido_en_movimiento(self):
        self.assertEqual(self.v.paso(100.4,self.o,detenido=False),Mando())
        self.assertEqual(self.v.estado,'FALLA')
    def test_retraso_no_permitido_sin_seguridad(self):
        self.assertEqual(self.v.paso(100.4,self.o,seguro=False),Mando())
        self.assertEqual(self.v.estado,'FALLA')
    def test_retraso_despues_de_medicion(self):
        self.v.paso(100.05,self.o,self.medida(100.05))
        self.assertEqual(self.v.estado,'CORRIGIENDO')
        self.assertEqual(self.v.paso(100.4,self.o,self.medida(100.4)),Mando())
        self.assertEqual(self.v.estado,'FALLA')
        self.assertIn('dt=',self.v.motivo)
    def test_retraso_no_permitido_con_mando_previo(self):
        self.v.anterior=Mando(v=.05)
        self.assertEqual(self.v.paso(100.4,self.o),Mando())
        self.assertEqual(self.v.estado,'FALLA')
