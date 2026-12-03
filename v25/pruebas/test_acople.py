import unittest
from math import pi, sin, cos, hypot
from carrito.acople import Acoplador, Medicion
from carrito.navegacion import Pose, DOCKS, normalizar_angulo


class TestAcople(unittest.TestCase):
    def setUp(self):
        self.d = DOCKS[2]

    def medir(self, t, x=0., y=0., a=0., id_tag=2):
        return Medicion(Pose(self.d.x+x,self.d.y+y,self.d.theta+a),id_tag,t)

    def test_acople_directo(self):
        ac=Acoplador(2,0.)
        self.assertEqual(ac.paso(0.,self.medir(0.)).estado,'VERIFICANDO')
        o=ac.paso(.21,self.medir(.21))
        self.assertEqual((o.estado,o.reintentos,o.v,o.w),('ACOPLADO',0,0,0))

    def test_limites_inclusivos(self):
        ac=Acoplador(2,0.)
        ac.paso(0.,self.medir(0.,.04,0,pi/30))
        self.assertEqual(ac.paso(.21,self.medir(.21,.04,0,pi/30)).estado,'ACOPLADO')

    def test_avance_y_retroceso(self):
        for x,signo in [(-.10,1),(.10,-1)]:
            o=Acoplador(2,0.).paso(0.,self.medir(0.,x))
            self.assertEqual(o.estado,'CORRIGIENDO')
            self.assertGreater(o.v*signo,0)
            self.assertLessEqual(abs(o.v),.08)
            self.assertLessEqual(abs(o.w),.5)

    def test_alineacion_angular(self):
        for a in [-.2,.2]:
            o=Acoplador(2,0.).paso(0.,self.medir(0.,a=a))
            self.assertEqual(o.v,0)
            self.assertLess(o.w*a,0)
            self.assertLessEqual(abs(o.w),.5)

    def test_tag_incorrecto(self):
        o=Acoplador(2,0.).paso(0.,self.medir(0.,id_tag=1))
        self.assertEqual((o.estado,o.v,o.w),('FALLA',0,0))

    def test_medicion_antigua_o_ausente(self):
        for m in [None,self.medir(-.3),self.medir(.1)]:
            self.assertEqual(Acoplador(2,0.).paso(0.,m).estado,'FALLA')

    def test_seguridad(self):
        ac=Acoplador(2,0.)
        ac.paso(0.,self.medir(0.,-.1))
        o=ac.paso(.1,self.medir(.1,-.1),seguro=False)
        self.assertEqual((o.estado,o.v,o.w),('FALLA',0,0))
        self.assertEqual(ac.paso(.2,self.medir(.2)).estado,'FALLA')

    def test_dos_reintentos(self):
        ac=Acoplador(2,0.,duracion=.5)
        estados=[]
        for i in range(16):
            t=i/10
            o=ac.paso(t,self.medir(t,-.1))
            estados.append(o.estado)
            self.assertLessEqual(o.reintentos,2)
        self.assertIn('REMEDIR',estados)
        self.assertEqual((o.estado,o.reintentos,o.v,o.w),('FALLA',2,0,0))

    def test_remedir_exige_nueva_imagen(self):
        ac=Acoplador(2,0.,duracion=.2)
        ac.paso(0.,self.medir(0.,-.1))
        self.assertEqual(ac.paso(.2,self.medir(.2,-.1)).estado,'REMEDIR')
        o=ac.paso(.3,self.medir(.2,-.1))
        self.assertEqual((o.estado,o.reintentos,o.v,o.w),('REMEDIR',1,0,0))
        self.assertEqual(ac.paso(.4,self.medir(.4,-.1)).reintentos,2)

    def test_presupuesto_y_reloj(self):
        ac=Acoplador(2,0.,presupuesto=.5,duracion=.5)
        for t in [0.,.2,.4,.5]:
            o=ac.paso(t,self.medir(t,-.1))
        self.assertEqual(o.estado,'FALLA')
        self.assertIn('Presupuesto',o.motivo)
        self.assertEqual(Acoplador(2,0.).paso(.3,self.medir(.3)).estado,'FALLA')

    def test_fuera_de_zona(self):
        self.assertEqual(Acoplador(2,0.).paso(0.,self.medir(0.,-.5)).estado,'FALLA')

    def test_demo_cinematica(self):
        ac=Acoplador(2,0.)
        p=Pose(self.d.x-.08,self.d.y+.002,self.d.theta+.12)
        for i in range(81):
            t=i*.05
            o=ac.paso(t,Medicion(p,2,t))
            if o.estado in ('ACOPLADO','FALLA'):
                break
            p=Pose(p.x+o.v*cos(p.theta)*.05,p.y+o.v*sin(p.theta)*.05,normalizar_angulo(p.theta+o.w*.05))
        self.assertEqual(o.estado,'ACOPLADO')
        self.assertLessEqual(hypot(p.x-self.d.x,p.y-self.d.y),.04)
        self.assertLessEqual(abs(normalizar_angulo(p.theta-self.d.theta)),pi/30)

if __name__=='__main__':
    unittest.main()
