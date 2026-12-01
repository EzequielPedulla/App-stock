"""Calendario para elegir un rango de fechas tocando dos días: el primero es
el inicio, el segundo el final, y todo lo del medio queda pintado."""

import calendar
import tkinter as tk
from datetime import date, datetime, timedelta

import ttkbootstrap as ttk
from ttkbootstrap.constants import *


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DIAS = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"]

COLOR_EXTREMO = "#2e86c1"
COLOR_MEDIO = "#aed6f1"
COLOR_HOVER = "#d6eaf8"
COLOR_FONDO = "#ffffff"


def _fmt(d: date) -> str:
    return d.strftime('%d/%m/%Y')


def show_rango_calendario(parent, desde: date, hasta: date,
                          un_dia: bool = False):
    """Abre el calendario y devuelve (desde, hasta) o None si se cancela.
    Con `un_dia=True` se elige un solo día: al tocarlo se cierra y devuelve
    (día, día)."""
    resultado = {'rango': None}
    # Inicio y fin elegidos; mientras solo hay inicio, 'fin' es None.
    sel = {'ini': desde, 'fin': hasta, 'hover': None}
    mes = {'anio': hasta.year, 'mes': hasta.month}

    dialog = ttk.Toplevel(parent)
    dialog.title("Elegir día" if un_dia else "Elegir período")
    dialog.transient(parent)
    dialog.resizable(False, False)
    dialog.grab_set()

    main = ttk.Frame(dialog, padding=16)
    main.pack(fill=BOTH, expand=True)

    # --- navegación de mes ---
    nav = ttk.Frame(main)
    nav.pack(fill=X, pady=(0, 8))
    ttk.Button(nav, text="◀", width=3, bootstyle="secondary-outline",
               command=lambda: cambiar_mes(-1)).pack(side=LEFT)
    titulo = ttk.Label(nav, text="", font=("Segoe UI", 17, "bold"),
                       anchor="center")
    titulo.pack(side=LEFT, fill=X, expand=True)
    ttk.Button(nav, text="▶", width=3, bootstyle="secondary-outline",
               command=lambda: cambiar_mes(1)).pack(side=RIGHT)

    grilla = tk.Frame(main, bg=COLOR_FONDO)
    grilla.pack()
    for c, nombre in enumerate(DIAS):
        tk.Label(grilla, text=nombre, width=4, bg=COLOR_FONDO, fg="#566573",
                 font=("Segoe UI", 12, "bold")).grid(row=0, column=c, pady=(0, 4))

    celdas = []  # 6 filas x 7 columnas de labels
    for f in range(6):
        fila = []
        for c in range(7):
            lbl = tk.Label(grilla, text="", width=4, height=1, bg=COLOR_FONDO,
                           font=("Segoe UI", 14), cursor="hand2")
            lbl.grid(row=f + 1, column=c, padx=0, pady=1, ipady=4)
            fila.append(lbl)
        celdas.append(fila)

    resumen = ttk.Label(main, text="", font=("Segoe UI", 14, "bold"),
                        anchor="center")
    resumen.pack(fill=X, pady=(10, 2))
    ayuda = ttk.Label(main, text="", font=("Segoe UI", 12),
                      foreground="#566573", anchor="center")
    ayuda.pack(fill=X, pady=(0, 8))

    botones = ttk.Frame(main)
    botones.pack(fill=X)
    aplicar_btn = ttk.Button(botones, text="Aplicar", bootstyle="success")
    aplicar_btn.pack(side=RIGHT, padx=(8, 0))
    ttk.Button(botones, text="Cancelar", bootstyle="secondary",
               command=dialog.destroy).pack(side=RIGHT)

    def rango_visible():
        """(inicio, fin) a pintar: con solo el inicio elegido, el fin
        provisorio es el día sobre el que está el mouse."""
        ini, fin = sel['ini'], sel['fin']
        if fin is None:
            fin = sel['hover'] or ini
        return (ini, fin) if ini <= fin else (fin, ini)

    def pintar():
        titulo.configure(text=f"{MESES[mes['mes'] - 1].capitalize()} "
                              f"{mes['anio']}")
        a, b = rango_visible()
        hoy = date.today()
        semanas = calendar.Calendar(firstweekday=0).monthdayscalendar(
            mes['anio'], mes['mes'])
        for f in range(6):
            for c in range(7):
                lbl = celdas[f][c]
                dia = semanas[f][c] if f < len(semanas) else 0
                if dia == 0:
                    lbl.configure(text="", bg=COLOR_FONDO, cursor="")
                    lbl._fecha = None
                    continue
                d = date(mes['anio'], mes['mes'], dia)
                lbl._fecha = d
                if d == a or d == b:
                    bg, fg = COLOR_EXTREMO, "white"
                elif a < d < b:
                    bg, fg = COLOR_MEDIO, "#1b2631"
                else:
                    bg, fg = COLOR_FONDO, "#1b2631"
                lbl.configure(
                    text=str(dia), bg=bg, fg=fg, cursor="hand2",
                    font=("Segoe UI", 14, "bold" if d == hoy else "normal"))
        if un_dia:
            resumen.configure(text=_fmt(sel['ini']))
            ayuda.configure(text="Tocá el día que querés ver.")
            aplicar_btn.pack_forget()
        elif sel['fin'] is None:
            resumen.configure(text=f"Desde el {_fmt(sel['ini'])} …")
            ayuda.configure(text="Ahora tocá el último día del período.")
            aplicar_btn.configure(state="disabled")
        else:
            a, b = sel['ini'], sel['fin']
            n = (b - a).days + 1
            resumen.configure(
                text=f"{_fmt(a)}  →  {_fmt(b)}"
                     f"   ({n} día{'s' if n != 1 else ''})")
            ayuda.configure(text="Tocá otro día para empezar de nuevo, "
                                 "o «Aplicar».")
            aplicar_btn.configure(state="normal")

    def cambiar_mes(delta: int):
        m = mes['mes'] - 1 + delta
        mes['anio'] += m // 12
        mes['mes'] = m % 12 + 1
        pintar()

    def tocar(lbl):
        d = getattr(lbl, '_fecha', None)
        if d is None:
            return
        if un_dia:
            resultado['rango'] = (d, d)
            dialog.destroy()
            return
        if sel['fin'] is None:
            # Segundo toque: cierra el rango (si es anterior, se da vuelta)
            sel['ini'], sel['fin'] = sorted((sel['ini'], d))
            sel['hover'] = None
        else:
            # Toque nuevo: empieza otro rango
            sel['ini'], sel['fin'], sel['hover'] = d, None, d
        pintar()

    def pasar(lbl):
        d = getattr(lbl, '_fecha', None)
        if d is not None and sel['fin'] is None and sel['hover'] != d:
            sel['hover'] = d
            pintar()

    for fila in celdas:
        for lbl in fila:
            lbl.bind('<Button-1>', lambda e, l=lbl: tocar(l))
            lbl.bind('<Enter>', lambda e, l=lbl: pasar(l))

    def aplicar(event=None):
        if sel['fin'] is None:
            return
        resultado['rango'] = (sel['ini'], sel['fin'])
        dialog.destroy()

    aplicar_btn.configure(command=aplicar)
    dialog.bind('<Return>', aplicar)
    dialog.bind('<Escape>', lambda e: dialog.destroy())

    pintar()
    dialog.update_idletasks()
    w, h = dialog.winfo_reqwidth(), dialog.winfo_reqheight()
    dialog.geometry(f"{w}x{h}+{(dialog.winfo_screenwidth() - w) // 2}"
                    f"+{(dialog.winfo_screenheight() - h) // 2}")
    parent.wait_window(dialog)
    return resultado['rango']


def parsear_fecha(texto: str, por_defecto: date = None) -> date:
    try:
        return datetime.strptime(texto.strip(), '%d/%m/%Y').date()
    except ValueError:
        return por_defecto or date.today()


def boton_fecha(parent, var, font=("Segoe UI", 16), on_change=None):
    """Botón que muestra la fecha de `var` (DD/MM/AAAA) y, al tocarlo, abre
    el calendario para elegir un día. Reemplaza a los campos de fecha con
    calendario desplegable."""
    def elegir():
        r = show_rango_calendario(
            btn.winfo_toplevel(), parsear_fecha(var.get()),
            parsear_fecha(var.get()), un_dia=True)
        if r:
            var.set(_fmt(r[0]))
            if on_change:
                on_change()
    btn = ttk.Button(parent, textvariable=var, bootstyle="primary",
                     width=12, command=elegir)
    return btn
