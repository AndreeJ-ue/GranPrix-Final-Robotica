import unittest
from math import cos,sin,pi,hypot
from carrito.tanda_vision import TandaVision,Mando,Medida
from carrito.navegacion import Pose,DOCKS,normalizar_angulo as wrap
from carrito.reset_pose import pose_global


def modelo(escala=1., vueltas=4):
    v=TandaVision(vueltas); p=DOCKS[1]; o=Pose(0,0,0); m=Mando(); dt=.05
    for i in range(14401):
        t=i*dt; d=DOCKS[v.dock]
        # Medición externa ideal de prueba: no se usa como odometría.
        z=Medida(v.dock,p,t,o) if hypot(p.x-d.x,p.y-d.y)<.3 else None
        m=v.paso(t,o,z,m==Mando())
        assert hypot(m.v,m.lateral)<=.100001 and abs(m.w)<=.5
        if v.estado in ('FIN','FALLA'): break
        p=Pose(p.x+escala*(m.v*cos(p.theta)-m.lateral*sin(p.theta))*dt,p.y+escala*(m.v*sin(p.theta)+m.lateral*cos(p.theta))*dt,wrap(p.theta+escala*m.w*dt))
        o=Pose(o.x+(m.v*cos(o.theta)-m.lateral*sin(o.theta))*dt,o.y+(m.v*sin(o.theta)+m.lateral*cos(o.theta))*dt,wrap(o.theta+m.w*dt))
    return v,p,t

class TestTandaVision(unittest.TestCase):
    def test_cuatro_vueltas(self):
        v,p,t=modelo(); self.assertEqual(v.estado,'FIN',v.motivo); self.assertEqual((v.vueltas,v.paradas),(4,16)); self.assertEqual(len(v.filas),17); self.assertLess(t,720); self.assertTrue(all(r['ok'] for r in v.filas))
    def test_escala_menor(self):
        v,p,t=modelo(.98); self.assertEqual(v.estado,'FIN',v.motivo); self.assertAlmostEqual(v.cal.cd,.98,places=3); self.assertAlmostEqual(v.cal.ca,.98,places=3)
    def test_escala_mayor(self):
        v,p,t=modelo(1.02); self.assertEqual(v.estado,'FIN',v.motivo); self.assertAlmostEqual(v.cal.cd,1.02,places=3); self.assertAlmostEqual(v.cal.ca,1.02,places=3)
    def test_sin_tag(self):
        v=TandaVision(); o=Pose(0,0,0)
        for i in range(25): self.assertEqual(v.paso(i*.05,o),Mando())
        self.assertEqual(v.estado,'FALLA'); self.assertEqual(v.paradas,0); self.assertFalse(v.filas[-1]['ok'])
    def test_tag_antiguo_ajeno(self):
        v=TandaVision(); o=Pose(0,0,0)
        self.assertFalse(v.fresca(1,Medida(1,DOCKS[1],.5,o))); self.assertFalse(v.fresca(1,Medida(2,DOCKS[2],1,o)))
    def test_reset_medido(self):
        v=TandaVision(); o=Pose(0,0,0); p=Pose(.41,.39,-pi/2)
        v.paso(0,o); v.paso(.05,o,Medida(1,p,.05,o)); q=pose_global(v.transformacion,o); self.assertAlmostEqual(q.x,p.x); self.assertAlmostEqual(q.y,p.y)
    def test_acople_lateral(self):
        v=TandaVision(); o=Pose(0,0,0); p=Pose(.46,.4,-pi/2)
        v.paso(0,o); v.paso(.05,o,Medida(1,p,.05,o)); m=v.paso(.1,o,Medida(1,p,.1,o)); self.assertLess(m.lateral,0); self.assertAlmostEqual(m.v,0); self.assertEqual(v.reintentos,1)
    def test_reintentos(self):
        v=TandaVision(); o=Pose(0,0,0); p=Pose(.46,.4,-pi/2)
        for i in range(100): v.paso(i*.05,o,Medida(1,p,i*.05,o))
        self.assertEqual(v.estado,'FALLA'); self.assertEqual(v.reintentos,2); self.assertIn('reintentos',v.motivo)
    def test_seguridad(self):
        v=TandaVision(); o=Pose(0,0,0); v.paso(0,o); self.assertEqual(v.paso(.05,o,seguro=False),Mando()); self.assertEqual(v.estado,'FALLA')
    def test_perdida_durante_acople(self):
        v=TandaVision(); o=Pose(0,0,0); p=Pose(.46,.4,-pi/2); v.paso(0,o); v.paso(.05,o,Medida(1,p,.05,o)); self.assertEqual(v.paso(.1,o,None),Mando()); self.assertEqual(v.estado,'FALLA')
