"""Estaciones ficticias por proceso; solo IPC o MQTT local bajo laboratorio/v25.
No importa ROS, no publica granprix, no controla actuadores.
"""
import multiprocessing as mp
import json
import queue
from time import monotonic
from carrito.comunicacion_mqtt import ClienteLocal, preparar
from estacion.estacion_virtual import EstacionVirtual

def trabajador(n, canal, raiz, mqtt):
    cliente = None
    try:
        e = EstacionVirtual(n)
        # Autorización del doble de laboratorio, jamás del juez.
        for t, m in preparar(n, 1)[1]:
            e.recibir_control(t, m)
        if mqtt:
            cliente = ClienteLocal(f"v25-{raiz.split('/')[-1]}-e{n}",
                                   [f"{raiz}/e{n}/+/solicitud"])
        canal.send(("listo", None))
        while True:
            if canal.poll(.02):
                op, dato = canal.recv()
                if op == "cerrar":
                    break
                if op == "control":
                    e.recibir_control(*dato)
                    canal.send(("control", None))
                elif op == "solicitud" and not mqtt:
                    canal.send(("resultado", e.procesar(dato)))
                elif op == "resumen":
                    canal.send(("resumen", e.resumen()))
                else:
                    raise ValueError("Operacion no admitida")
            if cliente:
                try:
                    t, payload = cliente.q.get(timeout=.02)
                except queue.Empty:
                    continue
                prefijo = f"{raiz}/e{n}/"
                if not t.startswith(prefijo) or not t.endswith("/solicitud"):
                    continue
                seq = t[len(prefijo):].split("/")[0]
                if not seq.isdecimal():
                    continue
                try:
                    r = e.procesar(json.loads(payload))
                    cliente.enviar(f"{prefijo}{seq}/resultado", r)
                except (ValueError, TypeError, KeyError):
                    continue
    except (EOFError, BrokenPipeError):
        pass
    except Exception as exc:
        try:
            canal.send(("error", repr(exc)))
        except OSError:
            pass
    finally:
        if cliente:
            cliente.cerrar()
        canal.close()

class EstacionProceso:
    def __init__(self, n, raiz, mqtt=False):
        ctx = mp.get_context("spawn")
        self.canal, hijo = ctx.Pipe()
        self.proceso = ctx.Process(target=trabajador, args=(n,hijo,raiz,mqtt))
        self.proceso.start()
        hijo.close()
        try:
            self.recibir("listo", 12)
        except BaseException:
            self.cerrar()
            raise

    def recibir(self, esperado, limite=2):
        if not self.canal.poll(limite):
            raise TimeoutError("Proceso virtual sin respuesta")
        tipo, dato = self.canal.recv()
        if tipo != esperado:
            raise RuntimeError(f"Respuesta IPC inesperada: {tipo}: {dato}")
        return dato

    def consultar(self, op, dato=None, esperado=None):
        self.canal.send((op,dato))
        return self.recibir(esperado or op)

    def cerrar(self):
        try:
            if self.proceso.is_alive():
                try:
                    self.canal.send(("cerrar",None))
                except OSError:
                    pass
                self.proceso.join(2)
            if self.proceso.is_alive():
                self.proceso.terminate()
                self.proceso.join(2)
        finally:
            self.canal.close()
