import unittest
from math import cos,sin,pi,hypot
from carrito.vuelta_ros import Vuelta,Mando
from carrito.navegacion import Pose,DOCKS,normalizar_angulo
from carrito.reset_pose import pose_global

class TestVueltaROS(unittest.TestCase):
    def test_inicio_marco(self):
        v=Vuelta(); p=Pose(0,0,0); v.paso(0,p)
        q=pose_global(v.transformacion,p)
        self.assertAlmostEqual(q.x,.4); self.assertAlmostEqual(q.y,.4); self.assertAlmostEqual(q.theta,-pi/2)
    def test_inicio_moviendo(self):
        v=Vuelta(); self.assertEqual(v.paso(0,Pose(0,0,0),False),Mando()); self.assertEqual(v.estado,'FALLA')
    def test_seguridad(self):
        v=Vuelta(); v.paso(0,Pose(0,0,0)); self.assertEqual(v.paso(.05,Pose(0,0,0),seguro=False),Mando()); self.assertEqual(v.estado,'FALLA')
    def test_reloj(self):
        v=Vuelta(); v.paso(0,Pose(0,0,0)); v.paso(.3,Pose(0,0,0)); self.assertEqual(v.estado,'FALLA')
    def test_fuera_zona(self):
        v=Vuelta(); v.paso(0,Pose(0,0,0)); v.paso(.05,Pose(10,0,0)); self.assertEqual(v.estado,'FALLA')
    def test_pit_movimiento(self):
        v=Vuelta(); p=Pose(0,0,0); v.paso(0,p)
        for i in range(1,8): v.paso(i*.05,p)
        self.assertEqual(v.estado,'INTERCAMBIO'); v.paso(.4,p,detenido=False); self.assertEqual(v.estado,'FALLA')
    def test_pit_limite(self):
        v=Vuelta(); p=Pose(0,0,0); v.paso(0,p)
        for i in range(1,202): v.paso(i*.05,p,detenido=False)
        self.assertEqual(v.estado,'FALLA'); self.assertIn('Pit',v.motivo)
    def test_vuelta_modelo(self):
        v=Vuelta(); p=Pose(0,0,0); dt=.05; anterior=Mando()
        for i in range(5000):
            m=v.paso(i*dt,p,detenido=(anterior==Mando()))
            self.assertLessEqual(abs(m.v),.1); self.assertLessEqual(abs(m.w),.5)
            if v.estado in ('FIN','FALLA'): break
            p=Pose(p.x+m.v*cos(p.theta)*dt,p.y+m.v*sin(p.theta)*dt,normalizar_angulo(p.theta+m.w*dt)); anterior=m
        self.assertEqual(v.estado,'FIN',v.motivo); self.assertEqual(v.paradas,4); self.assertEqual(v.vueltas,1); self.assertIsNone(v.pieza)
        self.assertEqual([e[2] for e in v.eventos if e[1]=='INTERCAMBIO_OK'],[1,2,3,4])
        q=pose_global(v.transformacion,p); self.assertLessEqual(hypot(q.x-.4,q.y-.4),.04)

    def test_cuatro_vueltas_modelo(self):
        v=Vuelta(4); p=Pose(0,0,0); dt=.05; anterior=Mando(); transformacion=None
        for i in range(14401):
            m=v.paso(i*dt,p,detenido=(anterior==Mando()))
            if transformacion is None: transformacion=v.transformacion
            self.assertIs(v.transformacion,transformacion)
            self.assertLessEqual(abs(m.v),.1); self.assertLessEqual(abs(m.w),.5)
            if v.estado in ('FIN','FALLA'): break
            p=Pose(p.x+m.v*cos(p.theta)*dt,p.y+m.v*sin(p.theta)*dt,normalizar_angulo(p.theta+m.w*dt)); anterior=m
        self.assertEqual(v.estado,'FIN',v.motivo); self.assertEqual(v.vueltas,4); self.assertEqual(v.paradas,16)
        self.assertEqual([e[2] for e in v.eventos if e[1]=='INTERCAMBIO_OK'],[1,2,3,4]*4)
        self.assertEqual(len([e for e in v.eventos if e[1]=='VUELTA_OK']),4)
        self.assertEqual([len(v.brazos[n].recepcion) for n in (2,3,4)],[4,4,4])
        self.assertTrue(all(not b.almacen for b in v.brazos.values())); self.assertIsNone(v.pieza)
        q=pose_global(v.transformacion,p); self.assertLessEqual(hypot(q.x-.4,q.y-.4),.04)
        self.assertLess(i*dt,720)
    def test_numero_vueltas(self):
        for n in (0,5,True,1.5):
            with self.assertRaises(ValueError): Vuelta(n)
    def test_inventario_agotado(self):
        v=Vuelta(4); v.brazos[1].almacen.clear(); p=Pose(0,0,0)
        for i in range(10): v.paso(i*.05,p)
        self.assertEqual(v.estado,'FALLA'); self.assertEqual(v.paradas,0)
