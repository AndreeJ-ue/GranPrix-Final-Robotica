"""Pruebas logicas aisladas.
Sin ROS, MQTT, actuadores ni hardware.
"""

import unittest
from dataclasses import replace
from carrito.maquina_estados import MaquinaEstados, Seguridad
from carrito.navegacion import DOCKS
from carrito.acople import Medicion, OrdenAcople

S = Seguridad(True, True, True, 0.)

class TestSeguridadIntegradaVirtual(unittest.TestCase):

    def preparar(self):
        m = MaquinaEstados()

        self.assertTrue(m.iniciar(0., S))

        self.assertTrue(m.acoplado(
            .2, S,
            Medicion(DOCKS[1], 1, .2),
            OrdenAcople("ACOPLADO")
        ))

        self.assertIsNotNone(m.solicitar(.2, S))
        return m

    def comprobar_fallo(self, seguridad):
        m = self.preparar()

        self.assertFalse(m.vigilar(.3, seguridad))
        self.assertEqual(m.estado, "FALLA")
        self.assertFalse(m.movimiento_permitido)

        respuesta = dict(
            equipo=1,
            ok=True,
            pieza_dejo="A",
            t_cambio=2.
        )

        self.assertFalse(
            m.resultado(2.2, S, 1, respuesta)
        )

        self.assertEqual(m.paradas, 0)
        self.assertIsNone(m.pieza)
        self.assertEqual(m.estado, "FALLA")

    def test_perdida_autorizacion(self):
        self.comprobar_fallo(
            replace(S, autorizado=False)
        )

    def test_bandera_roja(self):
        self.comprobar_fallo(
            replace(S, verde=False)
        )

    def test_desconexion(self):
        self.comprobar_fallo(
            replace(S, conectado=False)
        )

    def test_latido_caducado(self):
        self.comprobar_fallo(
            replace(S, edad_latido=1.5)
        )

    def test_estop(self):
        self.comprobar_fallo(
            replace(S, estop=True)
        )

if __name__ == "__main__":
    unittest.main()
