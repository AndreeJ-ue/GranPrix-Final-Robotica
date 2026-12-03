import unittest
from math import pi
from dataclasses import replace
import numpy as np
import cv2
from carrito.navegacion import Pose, normalizar_angulo
from carrito.vision_tag import MedicionTag, imagen_sintetica, detectar
from carrito.reset_pose import (componer, inversa, calcular_reset, pose_global,
    matriz_pose, inversa_3d, pose_desde_tag, validar_transformacion)

class TestResetPose(unittest.TestCase):
    def assertPose(self,a,b,tol=1e-9):
        self.assertAlmostEqual(a.x,b.x,delta=tol)
        self.assertAlmostEqual(a.y,b.y,delta=tol)
        self.assertAlmostEqual(normalizar_angulo(a.theta-b.theta),0,delta=tol)

    def test_identidad(self):
        a=Pose(2,3,.4)
        self.assertPose(calcular_reset(a,a),Pose(0,0,0))

    def test_traslacion(self):
        self.assertPose(calcular_reset(Pose(3,5,0),Pose(1,2,0)),Pose(2,3,0))

    def test_rotacion(self):
        self.assertPose(componer(Pose(0,0,pi/2),Pose(1,0,0)),Pose(0,1,pi/2))

    def test_inversa(self):
        a=Pose(3,-1,2)
        self.assertPose(componer(a,inversa(a)),Pose(0,0,0))

    def test_reset_completo(self):
        o=Pose(1,2,-2.8); m=Pose(2.5,.4,2.9)
        self.assertPose(pose_global(calcular_reset(m,o),o),m)

    def test_movimiento_posterior(self):
        o=Pose(1,2,.4); m=Pose(2,3,1.2); delta=Pose(.2,0,.1)
        self.assertPose(pose_global(calcular_reset(m,o),componer(o,delta)),componer(m,delta))

    def test_transformacion_invalida(self):
        T=np.eye(4); T[0,0]=-1
        with self.assertRaises(ValueError): validar_transformacion(T)

    @staticmethod
    def escenario():
        base=Pose(2.4,.4,.2)
        C=np.eye(4)
        C[:3,:3]=[[0,0,1],[-1,0,0],[0,-1,0]] # cámara óptica: derecha, abajo, frente
        C[:3,3]=[.1,0,.12]
        M=np.eye(4); M[:3,:3]=cv2.Rodrigues(np.array([.08,-.12,.02]))[0]
        M[:3,3]=[.01,0,.28]
        tag=matriz_pose(base)@C@M
        med=MedicionTag(2,.01,0,.28,(.08,-.12,.02),.1)
        return base,C,tag,med

    def test_pose_tag_3d(self):
        base,C,tag,med=self.escenario()
        self.assertPose(pose_desde_tag(med,tag,C,2),base)
        np.testing.assert_allclose(tag@inversa_3d(tag),np.eye(4),atol=1e-9)

    def test_tag_incorrecto_o_invalido(self):
        _,C,tag,med=self.escenario()
        for m,i in [(med,1),(replace(med,z=-1),2),(replace(med,error_px=3),2)]:
            with self.assertRaises(ValueError): pose_desde_tag(m,tag,C,i)

    def test_vision_sintetica_integrada(self):
        base,C,tag,_=self.escenario()
        img,K=imagen_sintetica(2)
        mediciones=detectar(img,K,esperado=2)
        self.assertEqual(len(mediciones),1)
        self.assertPose(pose_desde_tag(mediciones[0],tag,C,2),base,tol=.02)
