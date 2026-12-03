import csv
import json
import tempfile
import unittest
from pathlib import Path
from carrito.registro import exportar, CAMPOS

class TestRegistro(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.raiz=Path(self.tmp.name)/'nominal'; self.r=exportar(self.raiz)
    def leer(self,nombre,raiz=None):
        with ((raiz or self.raiz)/nombre).open(encoding='utf-8',newline='') as f: return list(csv.DictReader(f))
    def test_archivos(self):
        self.assertEqual({p.name for p in self.raiz.iterdir()},set(CAMPOS)|{'resumen.json'})
    def test_vueltas(self):
        v=self.leer('vueltas.csv'); self.assertEqual(len(v),4); self.assertTrue(all(x['valida']=='1' for x in v)); self.assertAlmostEqual(sum(float(x['tiempo']) for x in v),427.17,places=2)
    def test_sectores(self):
        for v in self.leer('vueltas.csv'):
            ss=sum(float(v[f's{i}']) for i in range(1,5)); self.assertGreater(ss,0); self.assertLess(ss,float(v['tiempo']))
    def test_pits(self):
        p=self.leer('pits.csv'); self.assertEqual(len(p),16); self.assertEqual([int(x['estacion']) for x in p],[1,2,3,4]*4); self.assertTrue(all(float(x['tiempo_pit'])<10 for x in p)); self.assertEqual([int(x['vuelta']) for x in p],[i for i in range(1,5) for _ in range(4)])
    def test_no_inventar(self):
        for n in ('sensores.csv','mensajes.csv','intervenciones.csv'): self.assertEqual(self.leer(n),[])
        self.assertTrue(all(x['error_pos_antes']==x['cd']==x['reintentos']=='' for x in self.leer('pits.csv')))
    def test_estres(self):
        raiz=self.raiz.parent/'estres'; r=exportar(raiz,True); self.assertEqual((r['estado'],r['vueltas_validas_virtuales'],r['intercambios_virtuales']),('FALLA',0,4)); self.assertEqual(self.leer('pits.csv',raiz)[-1]['estado'],'falla'); self.assertEqual(self.leer('vueltas.csv',raiz)[-1]['valida'],'0')
    def test_no_sobrescribir(self):
        with self.assertRaises(FileExistsError): exportar(self.raiz)
    def test_manifiesto(self):
        d=json.loads((self.raiz/'resumen.json').read_text(encoding='utf-8')); self.assertIn('NO evidencia oficial',d['origen']); self.assertEqual(d['filas']['estados_virtuales.csv'],len(self.leer('estados_virtuales.csv'))); self.assertEqual(self.leer('estados_virtuales.csv')[-1]['estado'],'FIN')
