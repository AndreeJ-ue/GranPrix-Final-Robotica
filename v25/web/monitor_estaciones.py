"""Dashboard local de solo lectura. No publica solicitudes ni órdenes."""
import json
from html import escape
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit
from integracion.watchdog_simulado import SupervisorVirtual


def configurar_cliente(cliente, supervisor):
    def conectar(client, userdata, flags, reason, properties):
        correcto = not reason.is_failure
        supervisor.conexion(correcto)
        if correcto:
            client.subscribe('granprix/estacion/+/estado')

    def desconectar(client, userdata, flags, reason, properties):
        supervisor.conexion(False)

    def recibir(client, userdata, msg):
        supervisor.mensaje_mqtt(msg.topic, msg.payload, msg.retain)

    cliente.on_connect = conectar
    cliente.on_disconnect = desconectar
    cliente.on_message = recibir
    return cliente


def crear_servidor(supervisor, puerto=8083):
    class Web(BaseHTTPRequestHandler):
        def do_GET(self):
            ruta = urlsplit(self.path).path
            resumen = supervisor.resumen()
            if ruta == '/api/estado':
                contenido = json.dumps(resumen).encode('utf-8')
                tipo = 'application/json; charset=utf-8'
            elif ruta == '/':
                tarjetas = ''
                for n, estado in resumen['estaciones'].items():
                    color = '#22c55e' if estado == 'LIBRE' else '#ef4444' if estado == 'OFFLINE' else '#f59e0b'
                    tarjetas += f'<article><h2>E{n}</h2><h3 style="color:{color}">{escape(estado)}</h3></article>'
                conexion = 'CONECTADO' if resumen['mqtt_conectado'] else 'DESCONECTADO'
                general = 'Cuatro estaciones disponibles' if resumen['todas_libres'] else 'Disponibilidad no confirmada'
                html = f'''<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="refresh" content="1">
<title>CapyTown - Estaciones</title><style>
body{{background:#0f172a;color:white;font-family:Arial;padding:clamp(16px,4vw,40px);max-width:1000px;margin:auto}}
main{{display:grid;grid-template-columns:repeat(2,1fr);gap:20px}}article{{background:#1e293b;padding:25px;border-radius:15px;text-align:center}}
h3{{font-size:28px}}a{{color:#93c5fd;margin-right:25px}}@media(max-width:450px){{main{{grid-template-columns:1fr}}}}</style></head><body>
<h1>CAPYTOWN | GranPrix</h1><p>Integración de estaciones · MQTT en vivo</p><p>SIMULACIÓN — SOLO LECTURA</p>
<p>Broker: {conexion} · {general}</p><p>Watchdog: {resumen['limite_segundos']} s sin mensajes.</p><main>{tarjetas}</main>
<p><a href="http://127.0.0.1:8082/">Race Control</a><a href="http://127.0.0.1:8081/">Telemetría ROS 2</a><a href="/api/estado">Estado JSON</a></p></body></html>'''
                contenido = html.encode('utf-8')
                tipo = 'text/html; charset=utf-8'
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', tipo)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(contenido)))
            self.end_headers()
            self.wfile.write(contenido)
    return ThreadingHTTPServer(('127.0.0.1', puerto), Web)


def main():
    import paho.mqtt.client as mqtt
    supervisor = SupervisorVirtual()
    cliente = configurar_cliente(mqtt.Client(mqtt.CallbackAPIVersion.VERSION2), supervisor)
    servidor = crear_servidor(supervisor)
    cliente.connect_async('127.0.0.1', 18883)
    cliente.loop_start()
    print('DASHBOARD MQTT: http://127.0.0.1:8083/', flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
        cliente.disconnect()
        cliente.loop_stop()


if __name__ == '__main__':
    main()
