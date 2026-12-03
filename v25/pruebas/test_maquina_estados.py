import unittest
from dataclasses import replace
from carrito.maquina_estados import MaquinaEstados, Seguridad, demo
from carrito.navegacion import DOCKS, Pose
from carrito.acople import Medicion, OrdenAcople

S = Seguridad(True,True,True,0.)

class TestMaquinaEstados(unittest.TestCase):
    def iniciar(self):
        m=MaquinaEstados(); self.assertTrue(m.iniciar(0.,S)); return m
    def espera(self):
        m=self.iniciar(); self.assertTrue(m.acoplado(.2,S,Medicion(DOCKS[1],1,.2),OrdenAcople('ACOPLADO'))); return m
    def intercambio(self):
        m=self.espera(); self.assertIsNotNone(m.solicitar(.2,S)); return m
    def salida(self):
        m=self.intercambio(); self.assertTrue(m.resultado(2.2,S,1,dict(equipo=1,ok=True,pieza_dejo='A',t_cambio=2.))); return m
    def test_sin_turno(self):
        m=MaquinaEstados(); self.assertFalse(m.iniciar(0.,replace(S,autorizado=False))); self.assertEqual(m.estado,'FALLA')
    def test_bandera_roja(self):
        m=self.iniciar(); self.assertFalse(m.vigilar(.1,replace(S,verde=False))); self.assertFalse(m.movimiento_permitido)
    def test_estop(self):
        m=self.iniciar(); self.assertFalse(m.vigilar(.1,replace(S,estop=True)))
    def test_latido(self):
        m=self.iniciar(); self.assertTrue(m.vigilar(.1,replace(S,edad_latido=1.49))); self.assertFalse(m.vigilar(.2,replace(S,edad_latido=1.5)))
    def test_pit_limite(self):
        m=self.iniciar(); self.assertFalse(m.vigilar(10.,S)); self.assertIn('Pit',m.motivo)
    def test_tanda_limite(self):
        m=self.iniciar(); self.assertFalse(m.vigilar(720.,S)); self.assertIn('tanda',m.motivo)
    def test_tag_invalido(self):
        m=self.iniciar(); self.assertFalse(m.acoplado(.2,S,Medicion(DOCKS[1],2,.2),OrdenAcople('ACOPLADO')))
    def test_pose_invalida(self):
        m=self.iniciar(); self.assertFalse(m.acoplado(.2,S,Medicion(Pose(.7,.4,0.),1,.2),OrdenAcople('ACOPLADO')))
    def test_medicion_caducada(self):
        m=self.espera(); self.assertIsNone(m.solicitar(.5,S)); self.assertEqual(m.estado,'FALLA')
    def test_resultado_invalido(self):
        m=self.intercambio(); self.assertFalse(m.resultado(2.,S,1,dict(equipo=1,ok=True,pieza_dejo='B',t_cambio=2.))); self.assertEqual(m.paradas,0)
    def test_resultado_ajeno(self):
        m=self.intercambio(); self.assertFalse(m.resultado(2.,S,1,dict(equipo=2,ok=True,pieza_dejo='A',t_cambio=2.)))
    def test_secuencia_y_reset(self):
        m=self.salida(); self.assertFalse(m.movimiento_permitido); self.assertTrue(m.salir(2.2,S,Medicion(DOCKS[1],1,2.2),Pose(0.,0.,0.))); self.assertEqual(m.map_odom,DOCKS[1]); self.assertEqual(m.dock,2); self.assertTrue(m.movimiento_permitido)
    def test_llegada_inesperada(self):
        m=self.salida(); m.salir(2.2,S,Medicion(DOCKS[1],1,2.2),DOCKS[1]); self.assertFalse(m.llegada(3.,S,3))
    def test_falla_enclavada(self):
        m=self.iniciar(); m.vigilar(.1,replace(S,conectado=False)); self.assertFalse(m.vigilar(.2,S)); self.assertFalse(m.iniciar(.3,S))
    def test_cuatro_vueltas(self):
        m,t=demo(False); self.assertEqual((m.estado,m.vueltas,m.paradas,m.pieza),('FIN',4,16,None)); self.assertLess(t,720)
    def test_estres(self):
        m,t=demo(False,estres=True); self.assertEqual(m.estado,'FALLA'); self.assertFalse(m.movimiento_permitido); self.assertLess(m.paradas,16); self.assertIn('reintentos',m.motivo)
