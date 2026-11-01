"""Sonidos suaves de aviso: uno cortito cuando algo se carga bien, otro para
la venta confirmada y otro, más grave, cuando sale un aviso o error.

Los sonidos se generan en memoria (sin archivos) a partir de una lista de
"melodías" a elegir, o se puede usar un archivo .wav propio. Cada evento, el
volumen y el encendido se guardan en la tabla config. Suenan en segundo
plano, sin frenar la app; si no hay sonido disponible (otro sistema, sin
placa de audio) simplemente no suena."""
import io
import math
import struct
import threading
import wave

try:
    import winsound
except ImportError:                      # fuera de Windows
    winsound = None

_RATE = 22050
_CLAVE = 'sonidos'                       # claves en la tabla config
_CLAVE_VOLUMEN = 'sonidos_volumen'
_PREFIJO_ARCHIVO = 'archivo:'

# Eventos: nombre interno -> (texto para mostrar, melodía por defecto)
EVENTOS = {
    'ok': ("Producto agregado a la venta", "Tic suave"),
    'venta': ("Venta confirmada", "Campanita doble"),
    'alerta': ("Aviso o error", "Alerta doble"),
}

# Melodías: nombre -> (notas [(Hz, segundos)], forma). 'campana' decae como
# una campanita; 'suave' mantiene el tono con entrada y salida suaves.
MELODIAS = {
    "Tic suave": ([(1175, 0.06), (1568, 0.07)], 'suave'),
    "Tic simple": ([(1320, 0.07)], 'suave'),
    "Doble tic": ([(1175, 0.05), (0, 0.04), (1175, 0.05)], 'suave'),
    "Campanita": ([(1568, 0.35)], 'campana'),
    "Campanita doble": ([(1175, 0.18), (1568, 0.30)], 'campana'),
    "Gota": ([(880, 0.18)], 'campana'),
    "Subida": ([(784, 0.07), (1047, 0.07), (1319, 0.12)], 'suave'),
    "Acorde alegre": ([(1047, 0.09), (1319, 0.09), (1568, 0.09),
                       (2093, 0.18)], 'campana'),
    "Grave suave": ([(330, 0.16), (262, 0.20)], 'suave'),
    "Grave corto": ([(247, 0.18)], 'suave'),
    "Alerta doble": ([(440, 0.12), (0, 0.05), (440, 0.12)], 'suave'),
    "Bajada": ([(659, 0.09), (523, 0.09), (392, 0.16)], 'suave'),
}
SIN_SONIDO = "Sin sonido"
ARCHIVO_PROPIO = "Archivo propio (.wav)…"

_cache: dict = {}
_activado = True
_volumen = 0.5                           # 0.05 (bajito) a 1.0 (fuerte)
_elegidos = {ev: datos[1] for ev, datos in EVENTOS.items()}
_eventos_activos = {ev: True for ev in EVENTOS}   # se apaga uno por uno
_lock = threading.Lock()


def _tono(notas, forma: str = 'suave') -> bytes:
    """WAV con una o más notas [(frecuencia Hz, segundos)], sin "clicks"."""
    muestras = []
    for freq, dur in notas:
        n = int(_RATE * dur)
        fade = max(1, int(_RATE * 0.012))
        for i in range(n):
            if freq <= 0:
                muestras.append(0)
                continue
            if forma == 'campana':
                amp = min(1.0, i / fade) * math.exp(-5.0 * i / n)
            else:
                amp = min(1.0, i / fade, (n - i) / fade)
            onda = math.sin(2 * math.pi * freq * i / _RATE)
            if forma == 'campana':      # un poco de armónico: suena a campana
                onda = 0.8 * onda + 0.2 * math.sin(
                    4 * math.pi * freq * i / _RATE)
            muestras.append(int(32767 * _volumen * amp * onda))
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(_RATE)
        w.writeframes(struct.pack('<%dh' % len(muestras), *muestras))
    return buf.getvalue()


def _sonar_melodia(eleccion: str) -> None:
    """Reproduce una melodía por nombre, o un archivo 'archivo:<ruta>'."""
    if not winsound or eleccion == SIN_SONIDO:
        return
    with _lock:
        try:
            if eleccion.startswith(_PREFIJO_ARCHIVO):
                winsound.PlaySound(eleccion[len(_PREFIJO_ARCHIVO):],
                                   winsound.SND_FILENAME)
                return
            if eleccion not in MELODIAS:
                return
            clave = (eleccion, _volumen)
            if clave not in _cache:
                notas, forma = MELODIAS[eleccion]
                _cache[clave] = _tono(notas, forma)
            # winsound no permite reproducir de memoria en forma asíncrona,
            # por eso se hace desde un hilo aparte (ver _lanzar).
            winsound.PlaySound(_cache[clave], winsound.SND_MEMORY)
        except Exception:
            pass                         # un sonido nunca debe romper la app


def _lanzar(eleccion: str) -> None:
    threading.Thread(target=_sonar_melodia, args=(eleccion,),
                     daemon=True).start()


def _reproducir(evento: str) -> None:
    if _activado and _eventos_activos.get(evento, True):
        _lanzar(_elegidos.get(evento, SIN_SONIDO))


def ok() -> None:
    """Se cargó bien (producto agregado a la venta, etc.)."""
    _reproducir('ok')


def venta() -> None:
    """Venta confirmada."""
    _reproducir('venta')


def alerta() -> None:
    """Hay un aviso o error que mirar."""
    _reproducir('alerta')


def probar(eleccion: str) -> None:
    """Suena una melodía aunque los sonidos estén apagados (para elegir)."""
    _lanzar(eleccion)


# ----- preferencias -----

def esta_activado() -> bool:
    return _activado


def get_volumen() -> float:
    return _volumen


def get_eleccion(evento: str) -> str:
    return _elegidos[evento]


def evento_activo(evento: str) -> bool:
    return _eventos_activos[evento]


def set_evento_activo(evento: str, valor: bool, db=None) -> None:
    _eventos_activos[evento] = bool(valor)
    if db is not None:
        db.set_config(f"{_CLAVE}_{evento}_activo", '1' if valor else '0')


def set_activado(valor: bool, db=None) -> None:
    global _activado
    _activado = bool(valor)
    if db is not None:
        db.set_config(_CLAVE, '1' if _activado else '0')


def set_volumen(valor: float, db=None) -> None:
    global _volumen
    _volumen = min(1.0, max(0.05, float(valor)))
    _cache.clear()
    if db is not None:
        db.set_config(_CLAVE_VOLUMEN, f"{_volumen:.2f}")


def set_eleccion(evento: str, eleccion: str, db=None) -> None:
    _elegidos[evento] = eleccion
    if db is not None:
        db.set_config(f"{_CLAVE}_{evento}", eleccion)


def cargar_preferencia(db) -> None:
    """Lee de la base cómo se dejaron los sonidos."""
    global _activado, _volumen
    _activado = db.get_config(_CLAVE) != '0'
    try:
        _volumen = min(1.0, max(0.05, float(
            db.get_config(_CLAVE_VOLUMEN) or _volumen)))
    except ValueError:
        pass
    _cache.clear()
    for ev, (_, por_defecto) in EVENTOS.items():
        _eventos_activos[ev] = db.get_config(f"{_CLAVE}_{ev}_activo") != '0'
        guardado = db.get_config(f"{_CLAVE}_{ev}")
        if guardado and (guardado == SIN_SONIDO or guardado in MELODIAS
                         or guardado.startswith(_PREFIJO_ARCHIVO)):
            _elegidos[ev] = guardado
        else:
            _elegidos[ev] = por_defecto


def instalar_en_avisos() -> None:
    """Hace que cada cartel de la app (información, advertencia, error o
    pregunta) haga sonar el sonido de aviso."""
    from tkinter import messagebox
    if getattr(messagebox, '_con_sonido', False):
        return

    def con_sonido(original):
        def envuelta(*args, **kwargs):
            alerta()
            return original(*args, **kwargs)
        return envuelta

    for nombre in ('showinfo', 'showerror', 'showwarning', 'askyesno', 'askokcancel',
                   'askretrycancel'):
        setattr(messagebox, nombre, con_sonido(getattr(messagebox, nombre)))
    messagebox._con_sonido = True
