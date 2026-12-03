import unittest
from math import cos,sin,pi,hypot
from tempfile import TemporaryDirectory
from pathlib import Path
import csv
from carrito.tanda_vision import TandaVision,Mando,Medida,guardar
from carrito.navegacion import Pose,DOCKS,normalizar_angulo as wrap

def modelo(cd,ca):
    v=TandaVision(4,estabilizar=True,recalibrar=True); p=DOCKS[1]; o=Pose(0,0,0); m=Mando(); dt=.05
    for i in range(14401):
        t=i*dt; d=DOCKS[v.dock]
        z=Medida(v.dock,p,t,o) if hypot(p.x-d.x,p.y-d.y)<.43 else None
        m=v.paso(t,o,z,m==Mando(),True,ca*m.w)
        assert hypot(m.v,m.lateral)<=.100001 and abs(m.w)<=.500001
        if v.estado in ('FIN','FALLA'): break
        p=Pose(p.x+cd*(m.v*cos(p.theta)-m.lateral*sin(p.theta))*dt,p.y+cd*(m.v*sin(p.theta)+m.lateral*cos(p.theta))*dt,wrap(p.theta+ca*m.w*dt))
        o=Pose(o.x+(m.v*cos(o.theta)-m.lateral*sin(o.theta))*dt,o.y+(m.v*sin(o.theta)+m.lateral*cos(o.theta))*dt,wrap(o.theta+m.w*dt))
    return v,t

class TestRecalibracionV23(unittest.TestCase):
    def preparar(self):
        v=TandaVision(estabilizar=True,recalibrar=True); v.preparar(0,DOCKS[1]); v.hist_cmd=[(0,0,0),(10,1.5,pi/2),(11,1.7,pi/2)]; return v
    def test_interpolacion(self):
        v=self.preparar(); v.capturar_cal(Medida(2,Pose(2.0,.4,0),10.5,Pose(0,0,0)))
        self.assertAlmostEqual(v.muestra_cal['dist_cmd'],1.6); self.assertAlmostEqual(v.muestra_cal['muestra_cd'],1)
    def test_no_aprende_hasta_verificar(self):
        v=self.preparar(); v.capturar_cal(Medida(2,Pose(2.08,.4,0),10.5,Pose(0,0,0)))
        self.assertEqual(v.cal.cd,1.); v.aplicar_cal(); self.assertAlmostEqual(v.cal.cd,1.01)
    def test_muestra_unica(self):
        v=self.preparar(); m=Medida(2,Pose(2.08,.4,0),10.5,Pose(0,0,0)); v.capturar_cal(m); v.capturar_cal(Medida(2,DOCKS[2],11,Pose(0,0,0))); v.aplicar_cal(); v.aplicar_cal(); self.assertEqual(len(v.reg_cal),1)
    def test_rechazo_fuera_rango(self):
        v=self.preparar(); v.capturar_cal(Medida(2,Pose(2.4,.4,0),10.5,Pose(0,0,0))); v.aplicar_cal(); self.assertEqual(v.cal.cd,1.); self.assertFalse(v.reg_cal[0]['acepta_cd'])
    def test_sin_historial(self):
        v=self.preparar(); v.capturar_cal(Medida(2,DOCKS[2],12,Pose(0,0,0))); v.aplicar_cal(); self.assertFalse(v.reg_cal[0]['acepta_ca']); self.assertEqual(v.cal.cd,1.)
    def test_desactivado(self):
        v=TandaVision(estabilizar=True); v.preparar(0,DOCKS[1]); v.capturar_cal(Medida(2,DOCKS[2],0,Pose(0,0,0))); v.aplicar_cal(); self.assertEqual(v.reg_cal,[])
    def test_modelo_menor(self):
        v,t=modelo(.98,.97); self.assertEqual(v.estado,'FIN',v.motivo); self.assertEqual(v.paradas,16); self.assertAlmostEqual(v.cal.cd,.98,delta=.004); self.assertAlmostEqual(v.cal.ca,.97,delta=.004)
    def test_modelo_mayor(self):
        v,t=modelo(1.02,1.03); self.assertEqual(v.estado,'FIN',v.motivo); self.assertAlmostEqual(v.cal.cd,1.02,delta=.004); self.assertAlmostEqual(v.cal.ca,1.03,delta=.004)
    def test_csv(self):
        v=self.preparar(); v.capturar_cal(Medida(2,Pose(2.08,.4,0),10.5,Pose(0,0,0))); v.aplicar_cal()
        with TemporaryDirectory() as d:
            guardar(Path(d),v)
            with open(Path(d)/'calibracion_vision.csv') as f: self.assertEqual(len(list(csv.DictReader(f))),1)
