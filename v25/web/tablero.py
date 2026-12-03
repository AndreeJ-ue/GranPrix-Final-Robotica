"""Tablero local de reproducción GranPrix. No controla ROS, MQTT ni hardware."""
import argparse
from bisect import bisect_right
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import RLock
from time import monotonic
from carrito.maquina_estados import demo

class Tablero:
    def __init__(self, estres=False, velocidad=10., reloj=monotonic):
        self.maquina, self.duracion = demo(verbose=False, estres=estres)
        self.hist = self.maquina.historial
        self.tiempos = [h[0] for h in self.hist]
        self.velocidad, self.reloj = velocidad, reloj
        self.estres = estres
        self.lock = RLock()
        self.base = 0.; self.inicio = None; self.modo = 'LISTO'
        self.eventos = []

    def _tiempo(self):
        if self.modo == 'REPRODUCIENDO':
            t = min(self.duracion, self.base + (self.reloj()-self.inicio)*self.velocidad)
            if t >= self.duracion:
                self.base = self.duracion; self.inicio = None; self.modo = self.maquina.estado
            return t
        return self.base

    def _registrar(self, accion, t):
        self.eventos.append({'t': round(t,2), 'accion': accion, 'origen':'web demo'})

    def accion(self, accion):
        with self.lock:
            t = self._tiempo()
            if accion == 'iniciar' and self.modo == 'LISTO':
                self.inicio = self.reloj(); self.modo = 'REPRODUCIENDO'
            elif accion == 'estop' and self.modo == 'REPRODUCIENDO':
                self.base = t; self.inicio = None; self.modo = 'E-STOP'; self._registrar(accion,t)
            elif accion == 'reset' and self.modo != 'LISTO':
                self._registrar(accion,t); self.base = 0.; self.inicio = None; self.modo = 'LISTO'
            elif accion == 'reiniciar_vuelta' and self.modo == 'REPRODUCIENDO':
                fronteras = [h[0] for j,h in enumerate(self.hist) if j and h[3]>self.hist[j-1][3] and h[0]<=t]
                self._registrar(accion,t); self.base = fronteras[-1] if fronteras else 0.; self.inicio = self.reloj()
            else:
                return False
            return True

    def estado(self):
        with self.lock:
            t = self._tiempo()
            hs = self.hist[:bisect_right(self.tiempos,t)] if self.modo != 'LISTO' else []
            actual = hs[-1] if hs else (0.,'LISTO',1,0,None)
            estaciones = {i:{'id':i,'estado':'libre','pit':None} for i in range(1,5)}
            vueltas = []; sectores = {}; llegada = {}; partida = None; comienzo = 0.; paradas = 0
            for h in hs:
                ts, estado, dock, vuelta, pieza = h
                if estado == 'ACOPLANDO':
                    llegada[dock] = ts
                    if partida is not None:
                        sectores[(dock-2)%4+1] = ts-partida; partida = None
                    estaciones[dock]['estado']='acoplando'
                elif estado == 'ESPERANDO': estaciones[dock]['estado']='esperando'
                elif estado == 'INTERCAMBIO': estaciones[dock]['estado']='intercambiando'
                elif estado == 'SALIENDO':
                    paradas += 1; estaciones[dock]['estado']='libre'
                    estaciones[dock]['pit']=round(ts-llegada[dock],2)
                elif estado == 'NAVEGANDO': partida=ts
                elif estado == 'FALLA': estaciones[dock]['estado']='falla'
                if vuelta > len(vueltas):
                    vueltas.append({'vuelta':vuelta,'total':round(ts-comienzo,2),'sectores':[round(sectores[i],2) if i in sectores else None for i in range(1,5)]})
                    comienzo=ts; sectores={}
            if actual[1]=='FIN': estaciones[actual[2]]['estado']='libre'
            fase = self.modo if self.modo in ('LISTO','E-STOP') else actual[1]
            bandera = 'ROJA' if fase in ('FALLA','E-STOP') else 'CUADROS' if fase=='FIN' else 'VERDE' if self.modo=='REPRODUCIENDO' else 'ESPERA'
            return {'modo':self.modo,'fase':fase,'bandera':bandera,'t':round(t,2),'velocidad_replay':self.velocidad,'escenario':'estrés' if self.estres else 'nominal','dock':actual[2], 'vueltas':actual[3], 'pieza':actual[4], 'intercambios':paradas,'estaciones':list(estaciones.values()),'tiempos':vueltas,'intervenciones':len(self.eventos),'eventos':list(self.eventos),'motivo':self.maquina.motivo if fase=='FALLA' else '', 'escalas':{'cd':self.maquina.calibrador.cd,'ca':self.maquina.calibrador.ca} if fase in ('FIN','FALLA') else None}


def servidor(tablero, puerto=8080):
    html=Path(__file__).with_name('index.html').read_bytes()
    class Handler(BaseHTTPRequestHandler):
        def responder(self, codigo, datos, tipo='application/json; charset=utf-8'):
            self.send_response(codigo); self.send_header('Content-Type',tipo); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(datos))); self.end_headers(); self.wfile.write(datos)
        def json(self,codigo,obj): self.responder(codigo,json.dumps(obj,ensure_ascii=False).encode())
        def do_GET(self):
            if self.path=='/': self.responder(200,html,'text/html; charset=utf-8')
            elif self.path=='/api/estado': self.json(200,tablero.estado())
            else: self.json(404,{'error':'Ruta inexistente'})
        def do_POST(self):
            if self.path!='/api/control': return self.json(404,{'error':'Ruta inexistente'})
            if self.headers.get('Origin') not in (None,f'http://localhost:{self.server.server_port}',f'http://127.0.0.1:{self.server.server_port}') or self.headers.get('Content-Type')!='application/json': return self.json(403,{'error':'Origen o tipo no permitido'})
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=1024: raise ValueError()
                obj=json.loads(self.rfile.read(n)); accion=obj['accion']
                if not isinstance(accion,str): raise ValueError()
            except (ValueError,TypeError,KeyError): return self.json(400,{'error':'Solicitud inválida'})
            ok=tablero.accion(accion); self.json(200 if ok else 409,{'ok':ok,'estado':tablero.estado()})
        def log_message(self,*args): pass
    return ThreadingHTTPServer(('127.0.0.1',puerto),Handler)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--puerto',type=int,default=8080); p.add_argument('--velocidad',type=float,choices=[1,5,10,20],default=10); p.add_argument('--estres',action='store_true'); a=p.parse_args()
    s=servidor(Tablero(a.estres,a.velocidad),a.puerto)
    print(f'TABLERO DEMO: http://localhost:{a.puerto} | reproducción x{a.velocidad:g} | sin hardware',flush=True)
    try: s.serve_forever()
    except KeyboardInterrupt: pass
    finally: s.server_close()
