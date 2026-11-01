"""Diálogo para elegir los sonidos de la app: encendido, volumen y qué suena
en cada caso (con botón para probar). Todo se guarda al instante."""

import os
from tkinter import filedialog

import ttkbootstrap as ttk
from ttkbootstrap.constants import *

from .. import sounds
from ..models.database import Database
from .cliente_dialogs import _centrar


def _texto_de(eleccion: str) -> str:
    if eleccion.startswith(sounds._PREFIJO_ARCHIVO):
        return "Archivo: " + os.path.basename(
            eleccion[len(sounds._PREFIJO_ARCHIVO):])
    return eleccion


def show_sonidos_dialog(parent, on_change=None) -> None:
    db = Database()
    dialog = ttk.Toplevel(parent)
    dialog.title("Sonidos")
    dialog.geometry("700x640")
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.grab_set()

    main = ttk.Frame(dialog, padding=25)
    main.pack(fill=BOTH, expand=True)
    ttk.Label(main, text="🔔 Sonidos de la app",
              font=("Segoe UI", 20, "bold")).pack(anchor=W, pady=(0, 10))

    activado = ttk.BooleanVar(value=sounds.esta_activado())

    def cambiar_activado():
        sounds.set_activado(activado.get(), db)
        if on_change:
            on_change()
    ttk.Checkbutton(main, text="Sonidos activados", variable=activado,
                    command=cambiar_activado, bootstyle="round-toggle"
                    ).pack(anchor=W, pady=(0, 12))

    fila_vol = ttk.Frame(main)
    fila_vol.pack(fill=X, pady=(0, 14))
    ttk.Label(fila_vol, text="Volumen:", font=("Segoe UI", 15, "bold")
              ).pack(side=LEFT, padx=(0, 10))
    etiqueta_vol = ttk.Label(fila_vol, width=5, font=("Segoe UI", 14))

    def cambiar_volumen(valor):
        sounds.set_volumen(float(valor) / 100, db)
        etiqueta_vol.configure(text=f"{int(float(valor))}%")
    escala = ttk.Scale(fila_vol, from_=5, to=100, orient=HORIZONTAL,
                       command=cambiar_volumen,
                       value=sounds.get_volumen() * 100)
    escala.pack(side=LEFT, fill=X, expand=True)
    etiqueta_vol.pack(side=LEFT, padx=(10, 0))
    etiqueta_vol.configure(text=f"{int(sounds.get_volumen() * 100)}%")

    opciones = list(sounds.MELODIAS) + [sounds.SIN_SONIDO,
                                        sounds.ARCHIVO_PROPIO]
    for evento, (texto, _) in sounds.EVENTOS.items():
        encabezado = ttk.Frame(main)
        encabezado.pack(fill=X, pady=(6, 2))
        ttk.Label(encabezado, text=texto, font=("Segoe UI", 15, "bold")
                  ).pack(side=LEFT)
        var_ev = ttk.BooleanVar(value=sounds.evento_activo(evento))
        ttk.Checkbutton(
            encabezado, text="Activado", variable=var_ev,
            bootstyle="round-toggle",
            command=lambda e=evento, v=var_ev: sounds.set_evento_activo(
                e, v.get(), db)).pack(side=RIGHT)
        fila = ttk.Frame(main)
        fila.pack(fill=X)
        combo = ttk.Combobox(fila, values=opciones, state="readonly",
                             font=("Segoe UI", 14), width=28)
        combo.set(_texto_de(sounds.get_eleccion(evento)))
        combo.pack(side=LEFT)

        def elegido(event, evento=evento, combo=combo):
            valor = combo.get()
            if valor == sounds.ARCHIVO_PROPIO:
                ruta = filedialog.askopenfilename(
                    parent=dialog, title="Elegí un archivo de sonido",
                    filetypes=[("Sonido WAV", "*.wav")])
                if not ruta:
                    combo.set(_texto_de(sounds.get_eleccion(evento)))
                    return
                valor = sounds._PREFIJO_ARCHIVO + ruta
                combo.set(_texto_de(valor))
            sounds.set_eleccion(evento, valor, db)
            sounds.probar(valor)
        combo.bind('<<ComboboxSelected>>', elegido)
        ttk.Button(fila, text="▶ Probar", bootstyle="info-outline",
                   command=lambda e=evento: sounds.probar(
                       sounds.get_eleccion(e))
                   ).pack(side=LEFT, padx=(10, 0))

    ttk.Label(main, text="Los cambios se guardan solos. Para usar un sonido "
                         "tuyo, elegí \"Archivo propio\" (tiene que ser .wav).",
              font=("Segoe UI", 12), foreground="#566573", wraplength=640
              ).pack(anchor=W, pady=(14, 0))

    ttk.Button(main, text="Cerrar (Esc)", bootstyle="secondary",
               command=dialog.destroy).pack(side=BOTTOM, anchor=E)
    dialog.bind('<Escape>', lambda e: dialog.destroy())
    _centrar(dialog)
