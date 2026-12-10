r"""Arma eq05_carrito.tar.gz en Descargas (ruta sin tildes, para scp desde PowerShell).

    py carrito/scripts/armar_paquete.py            (desde la carpeta del repo)

Contiene el paquete capytown_carrito (sin cachés), los scripts de instalación y la rueda de
paho-mqtt que haya en carrito/scripts/ruedas/. Luego, en PowerShell:
    scp $HOME\Downloads\eq05_carrito.tar.gz pi@10.42.0.1:/home/pi/
    ssh pi@10.42.0.1 'tar xzf eq05_carrito.tar.gz && bash eq05_carrito/instalar_eq05.sh'
"""
import hashlib
import tarfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
PAQUETE = AQUI.parent / "capytown_carrito"
SALIDA = Path.home() / "Downloads" / "eq05_carrito.tar.gz"
FUERA = {"__pycache__", ".pytest_cache", "build", "install", "log"}


def filtro(info: tarfile.TarInfo):
    if FUERA.intersection(Path(info.name).parts) or info.name.endswith(".pyc"):
        return None
    info.uid = info.gid = 1000
    info.uname = info.gname = "pi"
    info.mode = 0o755 if info.isdir() or info.name.endswith(".sh") else 0o644
    return info


def main():
    ruedas = sorted((AQUI / "ruedas").glob("*.whl"))
    if not ruedas:
        raise SystemExit("falta la rueda de paho-mqtt en carrito/scripts/ruedas/")
    with tarfile.open(SALIDA, "w:gz") as tar:
        tar.add(PAQUETE, "eq05_carrito/capytown_carrito", filter=filtro)
        for s in ("instalar_eq05.sh", "ordenar_eq05.sh", "verificar_eq05.sh", "liberar_eq05.sh", "diag_vision.py"):
            tar.add(AQUI / s, f"eq05_carrito/{s}", filter=filtro)
        for r in ruedas:
            tar.add(r, f"eq05_carrito/ruedas/{r.name}", filter=filtro)
    with tarfile.open(SALIDA) as tar:
        nombres = tar.getnames()
    sha = hashlib.sha256(SALIDA.read_bytes()).hexdigest()[:12]
    print(f"{SALIDA}  {SALIDA.stat().st_size / 1024:.0f} KB  {len(nombres)} archivos  sha256 {sha}")
    print("ruedas:", ", ".join(r.name for r in ruedas))


if __name__ == "__main__":
    main()
