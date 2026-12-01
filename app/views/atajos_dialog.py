"""Atajos de productos: a cada producto que se pasa seguido se le asigna un
número corto. En Ventas, escribir ese número en el código de barras vale
como escanear el producto."""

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
    # número (str) -> producto, lo que está armado en pantalla
    asignados = {a['codigo']: dict(a) for a in db.get_atajos()}
    guardado = {'ok': False}

    dialog = ttk.Toplevel(parent)
    dialog.title("Atajos de productos")
    dialog.geometry("1160x720")
    dialog.transient(parent)
    dialog.grab_set()
    _centrar(dialog)

    main = ttk.Frame(dialog, padding=18)
    main.pack(fill=BOTH, expand=True)
    ttk.Label(main, text="Atajos de productos",
              font=("Segoe UI", 20, "bold")).pack(anchor=W)
    ttk.Label(main, text="Ponele un número corto a los productos que pasás "
                         "seguido. Después, en Ventas, escribí ese número en "
                         "el código de barras y se agrega el producto, igual "
                         "que si lo escanearas.",
              font=("Segoe UI", 13), foreground="#566573", wraplength=1100,
              justify=LEFT).pack(anchor=W, pady=(0, 8))

    botones = ttk.Frame(main)
    botones.pack(side=BOTTOM, fill=X, pady=(10, 0))
    cuerpo = ttk.Frame(main)
    cuerpo.pack(fill=BOTH, expand=True)

    # --- izquierda: buscar el producto ---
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
    res = ttk.Treeview(izq, columns=("nombre", "codigo", "precio"),
                       show="headings", selectmode="browse", height=14)
    res.heading("nombre", text="Producto", anchor="center")
    res.heading("codigo", text="Código de barras", anchor="center")
    res.heading("precio", text="Precio", anchor="center")
    res.column("nombre", width=250, anchor="w")
    res.column("codigo", width=130, anchor="center")
    res.column("precio", width=90, anchor="center")
    res.pack(fill=BOTH, expand=True)
    resultados = {}

    # --- medio: número y acciones ---
    medio = ttk.Frame(cuerpo)
    medio.pack(side=LEFT, padx=14)
    ttk.Label(medio, text="Número:", font=("Segoe UI", 15, "bold")
              ).pack(anchor=W, pady=(40, 2))
    numero = ttk.Entry(medio, font=("Segoe UI", 20), width=8, justify=CENTER)
    numero.pack(pady=(0, 12))

    # --- derecha: lo ya asignado ---
    der = ttk.Frame(cuerpo)
    der.pack(side=LEFT, fill=BOTH, expand=True)
    total = ttk.Label(der, text="", font=("Segoe UI", 15, "bold"))
    total.pack(anchor=W, pady=(0, 30))
    lista = ttk.Treeview(der, columns=("n", "nombre", "codigo", "precio"),
                         show="headings", selectmode="browse", height=14)
    lista.heading("n", text="Número", anchor="center")
    lista.heading("nombre", text="Producto", anchor="center")
    lista.heading("codigo", text="Código de barras", anchor="center")
    lista.heading("precio", text="Precio", anchor="center")
    lista.column("n", width=70, anchor="center")
    lista.column("nombre", width=210, anchor="w")
    lista.column("codigo", width=130, anchor="center")
    lista.column("precio", width=90, anchor="center")
    lista.pack(fill=BOTH, expand=True)

    def proximo_libre() -> str:
        n = 1
        while str(n) in asignados:
            n += 1
        return str(n)

    def poner_numero(texto: str):
        numero.delete(0, 'end')
        numero.insert(0, texto)

    def buscar(*_):
        for i in res.get_children():
            res.delete(i)
        resultados.clear()
        texto = busqueda.get().strip()
        if len(texto) < 2:
            cuenta.configure(text="Escribí al menos 2 letras o números.")
            return
        productos = db.buscar_productos(texto, 100)
        con_numero = {a['id'] for a in asignados.values()}
        for p in productos:
            resultados[str(p['id'])] = dict(p)
            res.insert('', END, iid=str(p['id']),
                       values=(p['name'], p['barcode'], _precio(p)),
                       tags=('ya',) if p['id'] in con_numero else ())
        cuenta.configure(text="Sin resultados." if not productos
                         else f"{len(productos)} resultados")
    res.tag_configure('ya', foreground='#7b8794')

    def refrescar(seleccionar: str = None):
        for i in lista.get_children():
            lista.delete(i)
        for c in sorted(asignados, key=int):
            a = asignados[c]
            lista.insert('', END, iid=c,
                         values=(c, a['name'], a['barcode'], _precio(a)))
        total.configure(text=f"{len(asignados)} atajos")
        if seleccionar in lista.get_children():
            lista.selection_set(seleccionar)
        con_numero = {a['id'] for a in asignados.values()}
        for iid in res.get_children():
            res.item(iid, tags=('ya',) if int(iid) in con_numero else ())

    def validar_numero(texto: str, para_producto: int):
        """Devuelve el número normalizado, o None si no sirve (ya avisó)."""
        c = db.normalizar_atajo(texto)
        if c is None:
            messagebox.showerror(
                "Número", "Poné un número de 1 a 6 cifras (por ejemplo 5 o "
                "27).", parent=dialog)
            return None
        dueno = asignados.get(c)
        if dueno and dueno['id'] != para_producto:
            messagebox.showerror(
                "Número", f"El {c} ya es de «{dueno['name']}». Elegí otro "
                "número.", parent=dialog)
            return None
        if db.execute_query("SELECT 1 FROM products WHERE barcode = ?", (c,)):
            messagebox.showerror(
                "Número", f"El {c} ya es el código de barras de un "
                "producto. Elegí otro número.", parent=dialog)
            return None
        return c

    def agregar(event=None):
        sel = res.selection()
        if not sel and event is not None and event.keysym == 'Return':
            sel = res.get_children()[:1]
        if not sel:
            messagebox.showinfo(
                "Atajos", "Primero buscá y tocá un producto de la lista de "
                "la izquierda.", parent=dialog)
            return "break"
        p = resultados[sel[0]]
        c = validar_numero(numero.get() or proximo_libre(), p['id'])
        if c is None:
            return "break"
        # un producto tiene un solo número: si ya tenía otro, se cambia
        for k in [k for k, a in asignados.items() if a['id'] == p['id']]:
            del asignados[k]
        asignados[c] = {'codigo': c, 'id': p['id'], 'barcode': p['barcode'],
                        'name': p['name'], 'price': p['price'],
                        'unidad': p['unidad']}
        refrescar(c)
        poner_numero(proximo_libre())
        busqueda.focus()
        busqueda.select_range(0, 'end')
        return "break"

    def cambiar_numero():
        sel = lista.selection()
        if not sel:
            messagebox.showinfo(
                "Atajos", "Tocá primero el atajo de la lista de la derecha.",
                parent=dialog)
            return
        a = asignados[sel[0]]
        c = validar_numero(numero.get(), a['id'])
        if c is None or c == sel[0]:
            return
        del asignados[sel[0]]
        a['codigo'] = c
        asignados[c] = a
        refrescar(c)

    def quitar(event=None):
        sel = lista.selection()
        if sel:
            asignados.pop(sel[0], None)
            refrescar()
            poner_numero(proximo_libre())
        return "break"

    def sugerir():
        top = [dict(p) for p in db.get_mas_vendidos(15)]
        if not top:
            messagebox.showinfo(
                "Atajos", "Todavía no hay ventas para sugerir.", parent=dialog)
            return
        if asignados and not messagebox.askyesno(
                "Sugerir", "Esto reemplaza los atajos de acá por los 15 "
                "productos más vendidos de los últimos 90 días, numerados "
                "del 1 al 15. ¿Seguir?", parent=dialog):
            return
        asignados.clear()
        for n, p in enumerate(top, start=1):
            if db.execute_query(
                    "SELECT 1 FROM products WHERE barcode = ?", (str(n),)):
                continue
            asignados[str(n)] = {
                'codigo': str(n), 'id': p['id'], 'barcode': p['barcode'],
                'name': p['name'], 'price': p['price'], 'unidad': p['unidad']}
        refrescar()
        poner_numero(proximo_libre())

    def al_elegir_atajo(event=None):
        sel = lista.selection()
        if sel:
            poner_numero(sel[0])
    lista.bind('<<TreeviewSelect>>', al_elegir_atajo)

    ttk.Button(medio, text="Agregar ▶", bootstyle="success", width=16,
               command=agregar).pack(pady=(0, 6))
    ttk.Button(medio, text="Cambiar número", bootstyle="secondary", width=16,
               command=cambiar_numero).pack(pady=(0, 6))
    ttk.Button(medio, text="◀ Quitar", bootstyle="warning-outline", width=16,
               command=quitar).pack(pady=(0, 24))
    ttk.Button(medio, text="Sugerir los\n15 más vendidos", width=16,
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
    numero.bind('<Return>', agregar)
    lista.bind('<Delete>', quitar)

    def guardar():
        try:
            db.set_atajos([(c, a['id']) for c, a in asignados.items()])
        except ValueError as e:
            messagebox.showerror("Atajos", str(e), parent=dialog)
            return
        guardado['ok'] = True
        dialog.destroy()

    ttk.Button(botones, text="Guardar", bootstyle="success",
               command=guardar).pack(side=RIGHT, padx=(8, 0))
    ttk.Button(botones, text="Cancelar", bootstyle="secondary",
               command=dialog.destroy).pack(side=RIGHT)
    dialog.bind('<Escape>', lambda e: dialog.destroy())
    refrescar()
    poner_numero(proximo_libre())
    busqueda.focus()
    parent.wait_window(dialog)
    return guardado['ok']
