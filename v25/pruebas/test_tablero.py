import json
import unittest
from threading import Thread
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from web.tablero import Tablero, servidor

class Reloj:
    t=0.
    def __call__(self): return self.t

class TestTablero(unittest.TestCase):
    def setUp(self):
        self.r=Reloj(); self.b=Tablero(reloj=self.r)
    def test_listo(self):
        s=self.b.estado(); self.assertEqual((s['modo'],s['vueltas'],s['intervenciones']),('LISTO',0,0))
    def test_inicio(self):
        self.assertTrue(self.b.accion('iniciar')); self.r.t=1; self.assertEqual(self.b.estado()['t'],10); self.assertEqual(self.b.estado()['intervenciones'],0)
    def test_fin(self):
        self.b.accion('iniciar'); self.r.t=100; s=self.b.estado(); self.assertEqual((s['fase'],s['vueltas'],s['intercambios']),('FIN',4,16)); self.assertAlmostEqual(sum(v['total'] for v in s['tiempos']),427.17,places=1); self.assertTrue(all(all(t is not None for t in v['sectores']) for v in s['tiempos']))
    def test_estop(self):
        self.b.accion('iniciar'); self.r.t=2; self.b.accion('estop'); self.r.t=10; s=self.b.estado(); self.assertEqual((s['t'],s['fase'],s['intervenciones']),(20,'E-STOP',1)); self.assertFalse(self.b.accion('iniciar'))
    def test_reset(self):
        self.b.accion('iniciar'); self.b.accion('estop'); self.b.accion('reset'); s=self.b.estado(); self.assertEqual((s['t'],s['modo'],s['intervenciones']),(0,'LISTO',2))
    def test_reiniciar_vuelta(self):
        self.b.accion('iniciar'); self.r.t=15; self.assertEqual(self.b.estado()['vueltas'],1); self.b.accion('reiniciar_vuelta'); self.assertEqual(self.b.estado()['vueltas'],1); self.assertLess(self.b.estado()['t'],150); self.assertEqual(self.b.estado()['intervenciones'],1)
    def test_estres(self):
        b=Tablero(estres=True,reloj=self.r); b.accion('iniciar'); self.r.t=100; s=b.estado(); self.assertEqual((s['fase'],s['vueltas'],s['intercambios']),('FALLA',0,4)); self.assertTrue(s['motivo'])
    def test_http(self):
        s=servidor(self.b,0); th=Thread(target=s.serve_forever,daemon=True); th.start(); u=f'http://127.0.0.1:{s.server_port}'
        try:
            with urlopen(u+'/') as r: self.assertIn(b'GranPrix',r.read())
            with urlopen(u+'/api/estado') as r: self.assertEqual(json.load(r)['modo'],'LISTO')
            req=Request(u+'/api/control',data=b'{"accion":"iniciar"}',headers={'Content-Type':'application/json'})
            with urlopen(req) as r: self.assertTrue(json.load(r)['ok'])
            with self.assertRaises(HTTPError) as e: urlopen(req)
            self.assertEqual(e.exception.code,409)
        finally: s.shutdown(); s.server_close(); th.join()
