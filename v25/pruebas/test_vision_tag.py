import unittest
import cv2
import numpy as np
from carrito.vision_tag import (detectar, estimar_pose, imagen_sintetica,
                                matriz_camara, puntos_tag)

class TestVisionTag(unittest.TestCase):
    def test_cuatro_ids(self):
        for i in range(1,5):
            img,K=imagen_sintetica(i)
            self.assertEqual([m.id for m in detectar(img,K,esperado=i)],[i])
    def test_distancia(self):
        img,K=imagen_sintetica()
        m=detectar(img,K)[0]
        self.assertAlmostEqual(m.z,0.28,delta=0.005)
        self.assertAlmostEqual(m.x,0.01,delta=0.002)
    def test_id_incorrecto(self):
        img,K=imagen_sintetica(2)
        self.assertEqual(detectar(img,K,esperado=3),[])
    def test_id_ajeno(self):
        img,K=imagen_sintetica(5)
        self.assertEqual(detectar(img,K),[])
    def test_sin_tag(self):
        _,K=imagen_sintetica()
        self.assertEqual(detectar(np.full((480,640),255,np.uint8),K),[])
    def test_intrinsecos(self):
        with self.assertRaises(ValueError): matriz_camara(0,600,320,240)
    def test_esquinas_degeneradas(self):
        _,K=imagen_sintetica()
        with self.assertRaises(ValueError): estimar_pose(2,np.zeros((4,2)),K)
    def test_pose_proyectada(self):
        K=matriz_camara(600,600,320,240)
        r=np.array([.15,-.2,.1]); t=np.array([.02,-.01,.28])
        p=cv2.projectPoints(puntos_tag(),r,t,K,None)[0]
        m=estimar_pose(2,p,K)
        np.testing.assert_allclose([m.x,m.y,m.z],t,atol=1e-6)
        self.assertLess(m.error_px,1e-6)
