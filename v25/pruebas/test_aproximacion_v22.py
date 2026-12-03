import unittest
from math import hypot, pi, atan2
from unittest.mock import patch
import cv2
import numpy as np
from carrito.navegacion import Pose, DOCKS
from carrito.tanda_vision import TandaVision, Mando, Medida
from carrito.tags_virtuales import desde_arena, renderizar, medir
from carrito.vision_tag import estimar_pose, puntos_tag, matriz_camara
from carrito.reset_pose import calcular_reset

class TestAproximacionV22(unittest.TestCase):
    def test_pose_exacta_del_fallo(self):
        p=desde_arena(Pose(2.6288934767925576,.9783116153845389,
            2*atan2(.010351523523567196,.99994642415450451)))
        resultados=medir(renderizar(p),2)
        self.assertEqual(len(resultados),1)
        _,q,_=resultados[0]
        self.assertLess(hypot(q.x-p.x,q.y-p.y),.035)

    def test_ippe_no_finito(self):
        k=matriz_camara(600,600,320,240)
        esquinas=cv2.projectPoints(puntos_tag(),np.zeros(3),np.array([.01,0.,.65]),k,None)[0]
        original=cv2.solvePnPGeneric
        def resolver(*args,**kw):
            if kw['flags']==cv2.SOLVEPNP_IPPE:
                return 1,(np.full((3,1),np.nan),),(np.full((3,1),np.nan),),None
            return original(*args,**kw)
        with patch('cv2.solvePnPGeneric',side_effect=resolver):
            m=estimar_pose(2,esquinas,k)
        self.assertAlmostEqual(m.z,.65,places=5)

    def preparar(self):
        v=TandaVision(estabilizar=True); o=Pose(0,0,0); p=Pose(2.05,.4,0)
        v.estado='AVANZANDO'; v.dock=2; v.inicio=0.; v.tramo_t=0.; v.ultimo=1.; v.yaw_imu=0.
        v.transformacion=calcular_reset(p,o); v.rumbo=0.; v.dist_meta=2.
        m=v.paso(1.05,o,Medida(2,p,1.05,o),giro_imu=0.)
        self.assertEqual(v.estado,'APROXIMANDO'); self.assertGreater(m.v,0.)
        return v,o,p

    def test_perdida_breve(self):
        v,o,p=self.preparar()
        m=v.paso(1.10,o,None,giro_imu=0.)
        self.assertGreater(m.v,0.); self.assertLessEqual(hypot(m.v,m.lateral),.045001)
        self.assertEqual(v.paradas,0); self.assertIsNone(v.pit_t)

    def test_recupera_vision(self):
        v,o,p=self.preparar(); v.paso(1.10,o,None,giro_imu=0.)
        q=Pose(2.31,.4,0); o=Pose(.26,0,0)
        self.assertEqual(v.paso(1.15,o,Medida(2,q,1.15,o),giro_imu=0.),Mando())
        self.assertEqual(v.estado,'MEDIR'); self.assertEqual(v.paradas,0)

    def test_limite_distancia(self):
        v,o,p=self.preparar(); o=Pose(.11,0,0)
        self.assertEqual(v.paso(1.10,o,None,giro_imu=0.),Mando())

    def test_limite_tiempo_sin_vision(self):
        v,o,p=self.preparar()
        for i in range(1,161):
            m=v.paso(1.05+i*.05,o,None,giro_imu=0.)
            if i>=45: self.assertEqual(m,Mando())
        self.assertEqual(v.estado,'FALLA'); self.assertEqual(v.paradas,0)

    def test_plazo_con_vision(self):
        v,o,p=self.preparar()
        for i in range(1,161):
            t=1.05+i*.05; v.paso(t,o,Medida(2,p,t,o),giro_imu=0.)
        self.assertEqual(v.estado,'FALLA'); self.assertIn('agotada',v.motivo)

    def test_seguridad_en_recuperacion(self):
        v,o,p=self.preparar()
        self.assertEqual(v.paso(1.10,o,None,seguro=False,giro_imu=0.),Mando())
        self.assertEqual(v.estado,'FALLA')
