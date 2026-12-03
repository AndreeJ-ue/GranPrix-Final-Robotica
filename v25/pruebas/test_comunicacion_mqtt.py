import json
import unittest
from carrito.comunicacion_mqtt import (BANDERA,ESTADO,carrito_topico,estacion_topico,
    decodificar,mensaje,solicitud,preparar,SupervisorSimulado)
from estacion.estrategia import PoseDock

class TestComunicacionMQTT(unittest.TestCase):
    def setUp(self):
        self.s, controles = preparar()
        for t,m in controles: self.s.control(t,m)
        self.req=solicitud(1,2,PoseDock(.01,-.01,2),'A')
    def test_topicos(self):
        self.assertEqual(carrito_topico(1,'turno'),'granprix/eq01/turno')
        self.assertEqual(estacion_topico(2,'solicitud'),'granprix/estacion/2/solicitud')
        with self.assertRaises(ValueError): carrito_topico(11,'turno')
    def test_json(self):
        self.assertEqual(decodificar(json.dumps(self.req)),self.req)
    def test_version(self):
        for m in [dict(v=2,ts=1),dict(v=True,ts=1),dict(v=1,ts=float('nan'))]:
            with self.assertRaises(ValueError): decodificar(json.dumps(m))
    def test_intercambio(self):
        r=self.s.atender(self.req)
        self.assertTrue(r['ok']); self.assertEqual(r['pieza_dejo'],'B'); self.assertEqual(r['t_cambio'],4)
    def test_sin_turno(self):
        s=SupervisorSimulado(2); self.assertFalse(s.atender(self.req)['ok'])
        self.assertEqual(len(s.brazo.almacen),4)
    def test_turno_ajeno(self):
        self.assertFalse(self.s.atender(dict(self.req,equipo=2))['ok'])
    def test_bandera_roja(self):
        self.s.control(BANDERA,mensaje(bandera='roja')); self.assertFalse(self.s.atender(self.req)['ok'])
    def test_fase_inactiva(self):
        self.s.control(ESTADO,mensaje(fase='fin')); self.assertFalse(self.s.atender(self.req)['ok'])
    def test_pose_invalida(self):
        self.assertFalse(self.s.atender(dict(self.req,pose=dict(dx=.08,dy=0,dth=0)))['ok'])
        self.assertFalse(self.s.atender(dict(self.req,pose=dict(dx='0',dy=0,dth=0)))['ok'])
    def test_dock_pieza(self):
        self.assertFalse(self.s.atender(dict(self.req,dock=3))['ok'])
        self.assertFalse(self.s.atender(dict(self.req,pieza_trae='C'))['ok'])
    def test_duplicado(self):
        a=self.s.atender(self.req); b=self.s.atender(self.req)
        self.assertEqual(a,b); self.assertEqual(len(self.s.brazo.almacen),3)
        self.assertFalse(self.s.atender(dict(self.req,pose=dict(dx=.02,dy=0,dth=0)))['ok'])
    def test_entrada_invalida(self):
        with self.assertRaises(ValueError): solicitud(1,2,PoseDock(0,0,0),'B')
        with self.assertRaises(ValueError): self.s.atender(dict(self.req,equipo=None))
