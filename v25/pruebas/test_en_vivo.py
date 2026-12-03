import unittest
from threading import Thread
from urllib.request import urlopen
from urllib.error import HTTPError
import json, math
from web.en_vivo import Datos, yaw, servidor, jpeg_imagen

class TestEnVivo(unittest.TestCase):
    def setUp(self):
        self.t=0.; self.d=Datos(lambda:self.t)
    def test_sin_datos(self):
        self.assertIsNone(self.d.estado()['odom']); self.assertIsNone(self.d.fila(1))
    def test_caducidad(self):
        self.d.actualizar('voltaje',12.); self.t=2; self.assertIsNone(self.d.reciente('voltaje'))
    def test_yaw(self):
        self.assertAlmostEqual(yaw((0,0,2**-.5,2**-.5)),math.pi/2)
    def test_yaw_invalido(self):
        with self.assertRaises(ValueError): yaw((0,0,0,0))
    def test_fila(self):
        self.d.actualizar('odom',dict(x=1,y=2,theta=3,v=4,w=5)); self.d.actualizar('imu',dict(ax=6,ay=7,az=8,gx=9,gy=10,gz=11)); self.d.actualizar('voltaje',12)
        self.assertEqual(self.d.fila(0),list(range(13)))
    def test_trayectoria(self):
        for i in range(4200): self.d.actualizar('odom',dict(x=i,y=0))
        self.assertEqual(len(self.d.estado()['trayectoria']),4096)
    def test_jpeg(self):
        self.assertTrue(jpeg_imagen(bytes([255,0,0,0]*2),2,1,4,'rgb8').startswith(b'\xff\xd8'))
        with self.assertRaises(ValueError): jpeg_imagen(b'',2,1,4,'rgb8')
    def test_http(self):
        s=servidor(self.d,0); h=Thread(target=s.serve_forever); h.start()
        try:
            root=f'http://127.0.0.1:{s.server_port}'
            with urlopen(root+'/?utm_source=chatgpt.com') as r: self.assertIn(b'Telemetr',r.read())
            with urlopen(root+'/api/telemetria') as r: self.assertIsNone(json.load(r)['odom'])
            with self.assertRaises(HTTPError) as cm: urlopen(root+'/camara.jpg')
            self.assertEqual(cm.exception.code,503)
            self.d.actualizar('jpeg',b'jpeg')
            with urlopen(root+'/camara.jpg?t=1') as r: self.assertEqual(r.read(),b'jpeg')
        finally: s.shutdown(); h.join(); s.server_close()

    def test_trayectoria_reposo(self):
        for i in range(5000): self.d.actualizar('odom',dict(x=-2,y=1))
        self.assertEqual(self.d.estado()['trayectoria'],[[-2,1]])
        self.d.actualizar('odom',dict(x=-1.98,y=1))
        self.assertEqual(len(self.d.estado()['trayectoria']),2)
