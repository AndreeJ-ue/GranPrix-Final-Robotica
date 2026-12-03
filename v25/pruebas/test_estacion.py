import unittest
from math import sin, cos, radians
from estacion.estrategia import EstrategiaDeCambio, PoseDock, centro_cuna, ROLES
from estacion.brazo_simulado import BrazoSimulado

P = PoseDock(0,0,0)
class TestEstacion(unittest.TestCase):
    def test_carga(self):
        b = BrazoSimulado(['A']); r=EstrategiaDeCambio(1,b).cambiar(P,None)
        self.assertTrue(r.ok); self.assertEqual((b.cuna,b.almacen,r.t_cambio),('A',[],2))
    def test_intercambio_ab(self):
        b=BrazoSimulado(['B'],'A'); r=EstrategiaDeCambio(2,b).cambiar(P,'A')
        self.assertTrue(r.ok); self.assertEqual((b.recepcion,b.cuna,r.t_cambio),(['A'],'B',4))
    def test_intercambio_bc(self):
        b=BrazoSimulado(['C'],'B'); self.assertTrue(EstrategiaDeCambio(3,b).cambiar(P,'B').ok)
        self.assertEqual((b.recepcion,b.cuna),(['B'],'C'))
    def test_descarga(self):
        b=BrazoSimulado(cuna='C'); r=EstrategiaDeCambio(4,b).cambiar(P,'C')
        self.assertTrue(r.ok); self.assertIsNone(b.cuna); self.assertEqual(b.recepcion,['C'])
    def test_pose_invalida(self):
        b=BrazoSimulado(['A']); e=EstrategiaDeCambio(1,b)
        for p in (PoseDock(.04,.01,0),PoseDock(0,0,6.1),PoseDock(float('nan'),0,0)):
            self.assertFalse(e.cambiar(p,None).ok)
        self.assertEqual(b.operaciones,[])
    def test_limites(self):
        b=BrazoSimulado(['A']); self.assertTrue(EstrategiaDeCambio(1,b).cambiar(PoseDock(.04,0,-6),None).ok)
    def test_pieza_incorrecta(self):
        b=BrazoSimulado(['B'],'C'); self.assertFalse(EstrategiaDeCambio(2,b).cambiar(P,'C').ok)
        self.assertEqual(b.operaciones,[])
    def test_sin_stock(self):
        b=BrazoSimulado(cuna='A'); self.assertFalse(EstrategiaDeCambio(2,b).cambiar(P,'A').ok)
        self.assertEqual(b.cuna,'A'); self.assertEqual(b.operaciones,[])
    def test_recepcion_llena(self):
        b=BrazoSimulado(['B'],'A',capacidad=0); self.assertFalse(EstrategiaDeCambio(2,b).cambiar(P,'A').ok)
        self.assertEqual(b.operaciones,[])
    def test_compensacion_cuna(self):
        x,y=centro_cuna(PoseDock(.01,.02,6)); self.assertAlmostEqual(x,.01+.11*sin(radians(6)))
        self.assertAlmostEqual(y,.02-.11*cos(radians(6)))
    def test_falla_parcial(self):
        b=BrazoSimulado(['B'],'A',fallar_en='dejar_recepcion'); e=EstrategiaDeCambio(2,b)
        self.assertFalse(e.cambiar(P,'A').ok); self.assertEqual(b.pinza,'A'); self.assertTrue(e.en_falla)
        b.fallar_en=None; self.assertFalse(e.cambiar(P,'A').ok); self.assertEqual(b.operaciones,['recoger_cuna'])
    def test_cuatro_vueltas(self):
        bs={n:BrazoSimulado([s]*4 if s else []) for n,(_,s) in ROLES.items()}
        es={n:EstrategiaDeCambio(n,b) for n,b in bs.items()}; pieza=None
        for _ in range(4):
            for n in ROLES:
                bs[n].cuna=pieza; r=es[n].cambiar(P,pieza); self.assertTrue(r.ok); pieza=r.pieza_dejo
            self.assertIsNone(pieza)
        self.assertEqual([len(bs[n].recepcion) for n in (2,3,4)],[4,4,4])
        self.assertTrue(all(not b.almacen for b in bs.values()))
    def test_rol_y_puerto(self):
        with self.assertRaises(ValueError): EstrategiaDeCambio(5,BrazoSimulado())
        with self.assertRaises(TypeError): EstrategiaDeCambio(1,object())
