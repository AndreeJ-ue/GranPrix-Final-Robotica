import unittest

from integracion.contrato_virtual import convertir
from estacion.estrategia import ROLES

class TestContratoVirtual(unittest.TestCase):

    def test_estaciones(self):
        for n in ROLES:
            with self.subTest(estacion=n):
                r = convertir(n, dict(
                    equipo=1,
                    ok=True,
                    pieza_dejo=ROLES[n][1],
                    t_cambio=2.0
                ))
                self.assertTrue(r.ok)

    def test_respuestas_invalidas(self):
        base = dict(
            equipo=1,
            ok=True,
            pieza_dejo="A",
            t_cambio=2.0
        )

        casos = [
            dict(base, equipo=2),
            dict(base, equipo=True),
            dict(base, ok=False),
            dict(base, pieza_dejo="C"),
            dict(base, t_cambio=-1),
            dict(base, t_cambio=11),
            dict(base, t_cambio=float("nan")),
            dict(base, t_cambio=True)
        ]

        for datos in casos:
            with self.subTest(datos=datos):
                with self.assertRaises(ValueError):
                    convertir(1, datos)

    def test_estacion_invalida(self):
        with self.assertRaises(ValueError):
            convertir(5, {})

if __name__ == "__main__":
    unittest.main()
