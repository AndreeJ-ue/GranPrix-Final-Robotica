"""Puente para la PC del lab: deja que los brazos (cable) lleguen al broker (Wi-Fi del carrito).

La PC tiene que estar en las dos redes: cable a la red de los brazos y Wi-Fi en la del carrito.
Escucha en el puerto 1883 de la PC y reenvía cada conexión al broker. No necesita instalar nada.

    py puente_pc.py                          # broker en la laptop: 10.42.0.139
    py puente_pc.py --broker 10.42.0.139 --puerto 1883

En los brazos, el broker es la IP de la PC en la red del lab (la que imprime este programa).
"""
import argparse
import socket
import threading


def copiar(a, b):
    try:
        while True:
            datos = a.recv(4096)
            if not datos:
                break
            b.sendall(datos)
    except OSError:
        pass
    finally:
        for s in (a, b):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            s.close()


def atender(cliente, quien, broker):
    try:
        destino = socket.create_connection(broker, 5)
        destino.settimeout(None)
    except OSError as e:
        print(f"{quien}: no llego al broker {broker[0]} ({e}). ¿La PC sigue en el Wi-Fi del carrito?", flush=True)
        cliente.close()
        return
    print(f"{quien}: conectado al broker", flush=True)
    threading.Thread(target=copiar, args=(cliente, destino), daemon=True).start()
    copiar(destino, cliente)
    print(f"{quien}: desconectado", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--broker", default="10.42.0.139")
    ap.add_argument("--puerto-broker", type=int, default=1883)
    ap.add_argument("--puerto", type=int, default=1883)
    a = ap.parse_args()
    broker = (a.broker, a.puerto_broker)
    try:
        socket.create_connection(broker, 5).close()
        print(f"broker {a.broker}: OK")
    except OSError as e:
        print(f"broker {a.broker}: NO RESPONDE ({e}). Revisar el Wi-Fi del carrito.")
    ips = sorted({x[4][0] for x in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)})
    print("IP de esta PC:", ", ".join(ips))
    print("Para los brazos: broker = la IP que NO es 10.42.0.x ni 127.x")
    s = socket.create_server(("0.0.0.0", a.puerto))
    print(f"puente escuchando en el puerto {a.puerto}. Ctrl+C para cerrar.", flush=True)
    s.settimeout(1.0)                      # para que Ctrl+C funcione en Windows
    while True:
        try:
            c, quien = s.accept()
        except socket.timeout:
            continue
        except KeyboardInterrupt:
            break
        c.settimeout(None)
        threading.Thread(target=atender, args=(c, quien[0], broker), daemon=True).start()


if __name__ == "__main__":
    main()
