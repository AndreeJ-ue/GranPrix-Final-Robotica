import unittest
from math import hypot, pi, cos, sin
import numpy as np
from carrito.tags_virtuales import (renderizar, medir, desde_arena, map_tag, BASE_CAM, ANCHO, ALTO)
from carrito.navegacion import DOCKS, Pose, normalizar_angulo
from carrito.reset_pose import calcular_reset, pose_global, validar_transformacion

class TestTagsVirtuales(unittest.TestCase):
    def test_cuatro_docks(self):
        for n,d in DOCKS.items():
            with self.subTest(dock=n):
                m=medir(renderizar(d),n)
                self.assertEqual(len(m),1)
                self.assertEqual(m[0][0],n)
                p=m[0][1]
                self.assertLess(hypot(p.x-d.x,p.y-d.y),.025)
                self.assertLess(abs(normalizar_angulo(p.theta-d.theta)),pi/30)
    def test_pose_desviada(self):
        for n,d in DOCKS.items():
            p=Pose(d.x+.012*cos(d.theta)+.008*sin(d.theta),d.y+.012*sin(d.theta)-.008*cos(d.theta),d.theta+.035)
            m=medir(renderizar(p),n)
            self.assertEqual(len(m),1)
            q=m[0][1]
            self.assertLess(hypot(q.x-p.x,q.y-p.y),.02)
            self.assertLess(abs(normalizar_angulo(q.theta-p.theta)),.05)
    def test_marcador_incorrecto(self):
        self.assertEqual(medir(renderizar(DOCKS[2]),1),[])
    def test_lejos(self):
        self.assertEqual(medir(renderizar(Pose(1.4,1.4,0))),[])
    def test_espaldas(self):
        p=DOCKS[2]
        self.assertEqual(medir(renderizar(Pose(p.x,p.y,pi))),[])
    def test_marcos(self):
        q=desde_arena(Pose(1,1,-pi/2))
        self.assertEqual(q,DOCKS[1])
        validar_transformacion(BASE_CAM)
        for n in DOCKS: validar_transformacion(map_tag(n))
    def test_formato(self):
        with self.assertRaises(ValueError): medir(np.zeros((10,10),np.uint8))
        self.assertEqual(renderizar(DOCKS[2]).shape,(ALTO,ANCHO,3))
    def test_reset_medido(self):
        p=medir(renderizar(DOCKS[2]),2)[0][1]
        o=Pose(2.5,.5,.1); q=pose_global(calcular_reset(p,o),o)
        self.assertAlmostEqual(q.x,p.x); self.assertAlmostEqual(q.y,p.y)
        self.assertAlmostEqual(normalizar_angulo(q.theta-p.theta),0)
