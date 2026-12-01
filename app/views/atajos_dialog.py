"""Elegir los productos de los botones de atajo de Ventas: se buscan, se
agregan y se ordenan (el primero es el botón 1 / Alt+1)."""

from tkinter import messagebox

import ttkbootstrap as ttk
from ttkbootstrap.constants import *

from ..models.database import Database
from ..utils import monto
from .cliente_dialogs import _centrar


def _precio(p) -> str:
    return monto(p['price']) + (" /kg" if p['unidad'] == 'kg' else "")


def show_atajos_dialog(parent) -> bool:
    """Devuelve True si se guardaron cambios."""
    db = Database()
    maximo = db.MAX_ATAJOS
    elegidos = [dict(p) for p in db.get_atajos()]   # en orden
    guardado = {'ok': False}

    dialog = ttk.Toplevel(parent)
    dialog.title("Atajos de productos")
    dialog.geometry("1120x700")
    dialog.transient(parent)
    dialog.grab_set()
    _centrar(dialog)

    main = ttk.Frame(dialog, padding=18)
    main.pack(fill=BOTH, expand=True)
    ttk.Label(main, text="⭐ Atajos de productos",
              font=("Segoe UI", 20, "bold")).pack(anchor=W)
    ttk.Label(main, text=f"Elegí hasta {maximo} productos que se pasan "
                         "seguido. Van a aparecer como botones en Ventas, de "
                         "a 12 por página (los primeros 9 de cada página "
                         "también con Alt+1 … Alt+9). Doble clic o Enter "
                         "agrega el producto.",
              font=("Segoe UI", 13), foreground="#566573", wraplength=1050,
              justify=LEFT).pack(anchor=W, pady=(0, 8))

    botones = ttk.Frame(main)
    botones.pack(side=BOTTOM, fill=X, pady=(10, 0))
    cuerpo = ttk.Frame(main)
    cuerpo.pack(fill=BOTH, expand=True)

    # --- izquierda: buscador ---
    izq = ttk.Frame(cuerpo)
    izq.pack(side=LEFT, fill=BOTH, expand=True)
    fila_b = ttk.Frame(izq)
    fila_b.pack(fill=X, pady=(0, 6))
    ttk.Label(fila_b, text="🔍", font=("Segoe UI", 15)).pack(side=LEFT)
    busqueda = ttk.Entry(fila_b, font=("Segoe UI", 15))
    busqueda.pack(side=LEFT, fill=X, expand=True, padx=(6, 0))
    cuenta = ttk.Label(izq, text="", font=("Segoe UI", 12),
                       foreground="#566573")
    cuenta.pack(anchor=W)
    res = ttk.Treeview(izq, columns=("nombre", "precio"), show="headings",
                       selectmode="browse", height=14)
    res.heading("nombre", text="Producto", anchor="center")
    res.heading("precio", text="Precio", anchor="center")
    res.column("nombre", width=330, anchor="w")
    res.column("precio", width=110, anchor="center")
    res.pack(fill=BOTH, expand=True)
    resultados = {}

    # --- medio: acciones ---
    medio = ttk.Frame(cuerpo)
    medio.pack(side=LEFT, padx=12)

    # --- derecha: los elegidos, en orden ---
    der = ttk.Frame(cuerpo)
    der.pack(side=LEFT, fill=BOTH, expand=True)
    total = ttk.Label(der, text="", font=("Segoe UI", 15, "bold"))
    total.pack(anchor=W, pady=(0, 30))
    lista = ttk.Treeview(der, columns=("n", "nombre", "precio"),
                         show="headings", selectmode="browse", height=14)
    lista.heading("n", text="Botón", anchor="center")
    lista.heading("nombre", text="Producto", anchor="center")
    lista.heading("precio", text="Precio", anchor="center")
    lista.column("n", width=60, anchor="center")
    lista.column("nombre", width=280, anchor="w")
    lista.column("precio", width=110, anchor="center")
    lista.pack(fill=BOTH, expand=True)

    def buscar(*_):
        for i in res.get_children():
            res.delete(i)
        resultados.clear()
        texto = busqueda.get().strip()
        if len(texto) < 2:
            cuenta.configure(text="Escribí al menos 2 letras o números.")
            return
        productos = db.buscar_productos(texto, 100)
        ya = {p['id'] for p in elegidos}
        for p in productos:
            resultados[str(p['id'])] = dict(p)
            res.insert('', END, iid=str(p['id']),
                       values=(p['name'], _precio(p)),
                       tags=('ya',) if p['id'] in ya else ())
        cuenta.configure(text="Sin resultados." if not productos
                         else f"{len(productos)} resultados")
    res.tag_configure('ya', foreground='#7b8794')

    def refrescar(seleccionar: int = None):
        for i in lista.get_children():
            lista.delete(i)
        for n, p in enumerate(elegidos, start=1):
            lista.insert('', END, iid=str(p['id']),
                         values=(n, p['name'], _precio(p)))
        total.configure(text=f"{len(elegidos)} de {maximo} atajos")
        if seleccionar is not None and str(seleccionar) in lista.get_children():
            lista.selection_set(str(seleccionar))
        for iid in res.get_children():
            ya = int(iid) in {p['id'] for p in elegidos}
            res.item(iid, tags=('ya',) if ya else ())

    def agregar(event=None):
        sel = res.selection() or (res.get_children()[:1] if event is not None
                                  and event.keysym == 'Return' else ())
        for iid in sel:
            p = resultados.get(iid)
            if not p or any(x['id'] == p['id'] for x in elegidos):
                continue
            if len(elegidos) >= maximo:
                messagebox.showinfo(
                    "Atajos", f"Ya hay {maximo} atajos. Sacá alguno para "
                              "poner otro.", parent=dialog)
                break
            elegidos.append(p)
            refrescar(p['id'])
        return "break"

    def quitar(event=None):
        sel = lista.selection()
        if sel:
            elegidos[:] = [p for p in elegidos if str(p['id']) != sel[0]]
            refrescar()
        return "break"

    def mover(delta: int):
        sel = lista.selection()
        if not sel:
            return
        pid = int(sel[0])
        i = next(n for n, p in enumerate(elegidos) if p['id'] == pid)
        j = i + delta
        if 0 <= j < len(elegidos):
            elegidos[i], elegidos[j] = elegidos[j], elegidos[i]
            refrescar(pid)

    def sugerir():
        try:
            n = int(top_var.get())
            if not 1 <= n <= maximo:
                raise ValueError
        except ValueError:
            messagebox.showerror(
                "Atajos", f"Poné un número de 1 a {maximo} en «Top».",
                parent=dialog)
            return
        top = [dict(p) for p in db.get_mas_vendidos(n)]
        if not top:
            messagebox.showinfo(
                "Atajos", "Todavía no hay ventas para sugerir.", parent=dialog)
            return
        if elegidos and not messagebox.askyesno(
                "Sugerir", "Esto reemplaza los atajos que armaste acá por "
                "los productos más vendidos de los últimos 90 días. "
                "¿Seguir?", parent=dialog):
            return
        elegidos[:] = top
        refrescar()

    ttk.Button(medio, text="Agregar ▶", bootstyle="success", width=16,
               command=agregar).pack(pady=(60, 6))
    ttk.Button(medio, text="◀ Quitar", bootstyle="warning-outline", width=16,
               command=quitar).pack(pady=(0, 24))
    ttk.Button(medio, text="▲ Subir", bootstyle="secondary", width=16,
               command=lambda: mover(-1)).pack(pady=(0, 6))
    ttk.Button(medio, text="▼ Bajar", bootstyle="secondary", width=16,
               command=lambda: mover(1)).pack(pady=(0, 24))
    fila_top = ttk.Frame(medio)
    fila_top.pack(pady=(0, 6))
    ttk.Label(fila_top, text="Top:", font=("Segoe UI", 14, "bold")
              ).pack(side=LEFT, padx=(0, 6))
    top_var = ttk.StringVar(value="12")
    ttk.Spinbox(fila_top, from_=1, to=maximo, width=5, textvariable=top_var,
                font=("Segoe UI", 14)).pack(side=LEFT)
    ttk.Button(medio, text="✨ Sugerir los\nmás vendidos", width=16,
               bootstyle="info-outline", command=sugerir).pack()
    ttk.Label(medio, text="(últimos 90 días)", font=("Segoe UI", 11),
              foreground="#566573").pack()

    busqueda.bind('<KeyRelease>', buscar)
    busqueda.bind('<Down>', lambda e: (
        res.focus_set(), res.get_children() and res.selection_set(
            res.get_children()[0]), "break")[-1])
    busqueda.bind('<Return>', agregar)
    res.bind('<Double-1>', agregar)
    res.bind('<Return>', agregar)
    lista.bind('<Double-1>', quitar)
    lista.bind('<Delete>', quitar)

    def guardar():
        db.set_atajos([p['id'] for p in elegidos])
        guardado['ok'] = True
        dialog.destroy()

    ttk.Button(botones, text="Guardar", bootstyle="success",
               command=guardar).pack(side=RIGHT, padx=(8, 0))
    ttk.Button(botones, text="Cancelar", bootstyle="secondary",
               command=dialog.destroy).pack(side=RIGHT)
    dialog.bind('<Escape>', lambda e: dialog.destroy())
    refrescar()
    busqueda.focus()
    parent.wait_window(dialog)
    return guardado['ok']
