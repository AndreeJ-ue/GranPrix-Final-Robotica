"""Captura directa de la cámara del carrito con OpenCV, en un hilo propio (sin rclpy).

Como el código de Yahboom, abre /dev/video0 con cv2.VideoCapture en vez de pasar por un driver
ROS: la imagen de 1280x720 solo hace falta dentro de este proceso (para medir el tag), y lo que
sale hacia el resto (video por vuelta, tablero) va reducido y comprimido.

Medido en el Pi5 del eq05 (2026-12-01): /dev/video0 MJPG 1280x720 a 59 fps, 640x480 a 99 fps.

Siempre guarda solo el último cuadro: quien lo usa nunca procesa imágenes viejas. Si la cámara
falla o se desconecta, la vuelve a abrir cada `reintento` segundos.
"""
import threading
import time
from dataclasses import dataclass, field
from typing import Optional, Tuple

import cv2
import numpy as np


@dataclass
class Cuadro:
    imagen: np.ndarray       # BGR
    t: float                 # time.time() al leerlo (hora común, NTP)
    n: int                   # número de cuadro desde que arrancó


@dataclass
class Captura:
    fuente: object = 0                   # índice, "/dev/video0" o un archivo de video (pruebas)
    ancho: int = 1280
    alto: int = 720
    fps: int = 30
    fourcc: str = "MJPG"
    reintento: float = 2.0
    _cuadro: Optional[Cuadro] = field(default=None, init=False, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _hilo: Optional[threading.Thread] = field(default=None, init=False, repr=False)
    _seguir: bool = field(default=False, init=False, repr=False)
    leidos: int = field(default=0, init=False)
    fallos: int = field(default=0, init=False)
    aperturas: int = field(default=0, init=False)
    tam_real: Optional[Tuple[int, int]] = field(default=None, init=False)
    fps_medido: float = field(default=0.0, init=False)

    # ------------------------------------------------------------ apertura

    def _abrir(self):
        es_dispositivo = isinstance(self.fuente, int) or str(self.fuente).startswith("/dev/video")
        cap = cv2.VideoCapture(self.fuente, cv2.CAP_V4L2) if es_dispositivo else cv2.VideoCapture(str(self.fuente))
        if not cap.isOpened():
            cap.release()
            return None
        if es_dispositivo:
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*self.fourcc))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.ancho)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.alto)
            cap.set(cv2.CAP_PROP_FPS, self.fps)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.aperturas += 1
        return cap

    # ------------------------------------------------------------ hilo

    def iniciar(self):
        if self._hilo is None:
            self._seguir = True
            self._hilo = threading.Thread(target=self._bucle, name="captura", daemon=True)
            self._hilo.start()
        return self

    def detener(self):
        self._seguir = False
        if self._hilo is not None:
            self._hilo.join(timeout=2.0)
            self._hilo = None

    def _bucle(self):
        cap = None
        t_ventana, n_ventana = time.monotonic(), 0
        while self._seguir:
            if cap is None:
                cap = self._abrir()
                if cap is None:
                    self.fallos += 1
                    time.sleep(self.reintento)
                    continue
            ok, img = cap.read()
            if not ok or img is None:
                self.fallos += 1
                cap.release()
                cap = None
                time.sleep(self.reintento)
                continue
            self.leidos += 1
            self.tam_real = (img.shape[1], img.shape[0])
            with self._lock:
                self._cuadro = Cuadro(img, time.time(), self.leidos)
            n_ventana += 1
            ahora = time.monotonic()
            if ahora - t_ventana >= 1.0:
                self.fps_medido = n_ventana / (ahora - t_ventana)
                t_ventana, n_ventana = ahora, 0
        if cap is not None:
            cap.release()

    # ------------------------------------------------------------ lectura

    def ultimo(self, despues_de: int = 0) -> Optional[Cuadro]:
        """El cuadro más reciente, o None si no hay uno más nuevo que `despues_de`."""
        with self._lock:
            c = self._cuadro
        return c if c is not None and c.n > despues_de else None

    def esperar(self, timeout=3.0, despues_de: int = 0) -> Optional[Cuadro]:
        fin = time.monotonic() + timeout
        while time.monotonic() < fin:
            c = self.ultimo(despues_de)
            if c is not None:
                return c
            time.sleep(0.005)
        return None


def jpeg_reducido(imagen, ancho=854, alto=480, calidad=80) -> bytes:
    """Cuadro para el video por vuelta y el tablero (el reto pide al menos 640x480 a 15 fps)."""
    if (imagen.shape[1], imagen.shape[0]) != (ancho, alto):
        imagen = cv2.resize(imagen, (ancho, alto), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", imagen, [cv2.IMWRITE_JPEG_QUALITY, calidad])
    if not ok:
        raise ValueError("no se pudo codificar el JPEG")
    return buf.tobytes()
