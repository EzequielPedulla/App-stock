"""Estadística de productos: se ve cuánto se vende de un producto suelto o de
un grupo (ej. "Pan") por día, por semana y por día de la semana."""

import os
import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import messagebox, simpledialog

import ttkbootstrap as ttk
from ttkbootstrap.constants import *

from ..models.database import Database
from ..security import owner_lock, money
from ..services.estadisticas import calcular, variacion
from ..utils import monto, texto_cantidad, texto_dia
from .cliente_dialogs import _centrar
from .estilos import fix_label_backgrounds
from .scrollable_frame import ScrollableFrame


def formato_cantidad(valor: float, unidad: str, promedio: bool = False) -> str:
    """Una cantidad con su unidad: '42,5 kg', '350 g', '12' o, para
    promedios por unidad, '12,4'."""
    if unidad == 'kg':
        # Un solo decimal (7,4 kg) y, si es menos de un kilo, en gramos
        if valor < 1:
            return f"{round(valor * 1000)} g"
        return f"{valor:.1f}".replace('.', ',').replace(',0', '') + " kg"
    if promedio and valor != int(valor):
        return f"{valor:.1f}".replace('.', ',')
    return texto_cantidad(valor, 'u')


def _texto_precio(p: dict) -> str:
    return monto(p['price']) + (" /kg" if p.get('unidad') == 'kg' else "")


def _texto_stock(p: dict) -> str:
    return texto_cantidad(p.get('stock') or 0, p.get('unidad'))


# ----------------------------------------------------------------------
# Editor de los productos de un grupo
# ----------------------------------------------------------------------

def _editar_productos_grupo(parent, grupo_id: int, nombre: str) -> bool:
    """Busca productos y arma el grupo. Devuelve True si se guardó."""
    db = Database()
    en_grupo = {p['id']: p for p in db.get_productos_grupo(grupo_id)}
    guardado = {'ok': False}

    dialog = ttk.Toplevel(parent)
    dialog.title(f"Productos del grupo: {nombre}")
    dialog.geometry("1120x700")
    dialog.transient(parent)
    dialog.grab_set()
    _centrar(dialog)

    main = ttk.Frame(dialog, padding=18)
    main.pack(fill=BOTH, expand=True)
    ttk.Label(main, text=f"Productos de «{nombre}»",
              font=("Segoe UI", 20, "bold")).pack(anchor=W)
    ttk.Label(main, text="Escribí parte del nombre o el código (podés poner "
                         "varias palabras, ej: «pan dulce»). Doble clic o "
                         "Enter agrega el producto.",
              font=("Segoe UI", 13), foreground="#566573"
              ).pack(anchor=W, pady=(0, 8))

    botones = ttk.Frame(main)
    botones.pack(side=BOTTOM, fill=X, pady=(10, 0))

    cuerpo = ttk.Frame(main)
    cuerpo.pack(fill=BOTH, expand=True)

    izq = ttk.Frame(cuerpo)
    izq.pack(side=LEFT, fill=BOTH, expand=True)
    fila_b = ttk.Frame(izq)
    fila_b.pack(fill=X, pady=(0, 6))
    ttk.Label(fila_b, text="🔍", font=("Segoe UI", 15)).pack(side=LEFT)
    busqueda = ttk.Entry(fila_b, font=("Segoe UI", 15))
    busqueda.pack(side=LEFT, fill=X, expand=True, padx=(6, 0))
    ttk.Button(fila_b, text="✕", width=3, bootstyle="secondary",
               command=lambda: (busqueda.delete(0, 'end'), buscar())
               ).pack(side=LEFT, padx=(6, 0))
    cuenta = ttk.Label(izq, text="", font=("Segoe UI", 12),
                       foreground="#566573")
    cuenta.pack(anchor=W)

    columnas = (("nombre", "Producto", 300, "w"), ("precio", "Precio", 100,
                                                  "center"),
                ("stock", "Stock", 80, "center"))
    res = ttk.Treeview(izq, columns=[c[0] for c in columnas], show="headings",
                       selectmode="extended", height=14)
    for col, texto, ancho, anchor in columnas:
        res.heading(col, text=texto, anchor="center")
        res.column(col, width=ancho, anchor=anchor)
    res.pack(fill=BOTH, expand=True)

    medio = ttk.Frame(cuerpo)
    medio.pack(side=LEFT, padx=12)

    der = ttk.Frame(cuerpo)
    der.pack(side=LEFT, fill=BOTH, expand=True)
    ttk.Label(der, text="En el grupo", font=("Segoe UI", 15, "bold")
              ).pack(anchor=W, pady=(0, 30))
    grupo_tree = ttk.Treeview(der, columns=[c[0] for c in columnas],
                              show="headings", selectmode="extended",
                              height=14)
    for col, texto, ancho, anchor in columnas:
        grupo_tree.heading(col, text=texto, anchor="center")
        grupo_tree.column(col, width=ancho, anchor=anchor)
    grupo_tree.pack(fill=BOTH, expand=True)

    resultados = {}

    def buscar(*_):
        for i in res.get_children():
            res.delete(i)
        resultados.clear()
        texto = busqueda.get().strip()
        if len(texto) < 2:
            cuenta.configure(text="Escribí al menos 2 letras o números.")
            return
        productos = db.buscar_productos(texto, 200)
        for p in productos:
            resultados[str(p['id'])] = p
            res.insert('', END, iid=str(p['id']),
                       values=(p['name'], _texto_precio(p), _texto_stock(p)),
                       tags=('ya',) if p['id'] in en_grupo else ())
        cuenta.configure(
            text=("Sin resultados." if not productos else
                  f"{len(productos)} resultados" +
                  (" (mostrando los primeros 200: afiná la búsqueda)"
                   if len(productos) >= 200 else "")))
    res.tag_configure('ya', foreground='#7b8794')

    def refrescar_grupo():
        for i in grupo_tree.get_children():
            grupo_tree.delete(i)
        for pid, p in sorted(en_grupo.items(), key=lambda kv: kv[1]['name']):
            grupo_tree.insert('', END, iid=str(pid), values=(
                p['name'], _texto_precio(p), _texto_stock(p)))
        total.configure(text=f"{len(en_grupo)} productos en el grupo")
        for iid in res.get_children():
            res.item(iid, tags=('ya',) if int(iid) in en_grupo else ())

    def agregar(event=None, todos=False):
        for iid in (res.get_children() if todos else res.selection()):
            p = resultados.get(iid)
            if p:
                en_grupo[p['id']] = p
        refrescar_grupo()
        return "break"

    def quitar(event=None, todos=False):
        for iid in (grupo_tree.get_children() if todos
                    else grupo_tree.selection()):
            en_grupo.pop(int(iid), None)
        refrescar_grupo()
        return "break"

    ttk.Button(medio, text="Agregar ▶", bootstyle="success", width=14,
               command=agregar).pack(pady=(60, 6))
    ttk.Button(medio, text="Agregar todos\nlos resultados ▶▶",
               bootstyle="success-outline", width=14,
               command=lambda: agregar(todos=True)).pack(pady=(0, 24))
    ttk.Button(medio, text="◀ Quitar", bootstyle="warning-outline", width=14,
               command=quitar).pack(pady=(0, 6))
    ttk.Button(medio, text="◀◀ Quitar todos", bootstyle="danger-outline",
               width=14, command=lambda: quitar(todos=True)).pack()

    busqueda.bind('<KeyRelease>', buscar)
    busqueda.bind('<Down>', lambda e: (
        res.focus_set(), res.get_children() and res.selection_set(
            res.get_children()[0]), "break")[-1])
    busqueda.bind('<Return>', lambda e: (
        res.selection_set(res.get_children()[:1]), agregar())[-1]
        if res.get_children() else None)
    res.bind('<Double-1>', agregar)
    res.bind('<Return>', agregar)
    grupo_tree.bind('<Double-1>', quitar)
    grupo_tree.bind('<Delete>', quitar)

    total = ttk.Label(botones, text="", font=("Segoe UI", 14))
    total.pack(side=LEFT)

    def guardar():
        db.set_productos_grupo(grupo_id, list(en_grupo))
        guardado['ok'] = True
        dialog.destroy()

    ttk.Button(botones, text="Guardar", bootstyle="success",
               command=guardar).pack(side=RIGHT, padx=(8, 0))
    ttk.Button(botones, text="Cancelar", bootstyle="secondary",
               command=dialog.destroy).pack(side=RIGHT)
    dialog.bind('<Escape>', lambda e: dialog.destroy())
    refrescar_grupo()
    busqueda.focus()
    parent.wait_window(dialog)
    return guardado['ok']


# ----------------------------------------------------------------------
# Pantalla principal de estadísticas
# ----------------------------------------------------------------------

def show_estadisticas_dialog(parent) -> None:
    db = Database()
    estado = {'resultado': None, 'unidad': 'u', 'nombre': '', 'desglose': [],
              'producto': None}

    dialog = ttk.Toplevel(parent)
    dialog.title("Estadística de productos")
    dialog.geometry("1180x800")
    dialog.transient(parent)
    _centrar(dialog)

    # Con scroll: si el monitor es chico se llega a todo igual
    scroll = ScrollableFrame(dialog)
    scroll.pack(fill=BOTH, expand=True)
    main = ttk.Frame(scroll.interior, padding=16)
    main.pack(fill=BOTH, expand=True)
    estilo = ttk.Style()
    estilo.configure("Estad.Treeview", rowheight=30, font=('Segoe UI', 13))
    estilo.configure("Estad.Treeview.Heading", font=('Segoe UI', 13, 'bold'))
    ttk.Label(main, text="📈 Estadística de productos",
              font=("Segoe UI", 22, "bold")).pack(anchor=W)

    # --- qué mirar: un grupo o un producto suelto ---
    fila1 = ttk.Frame(main)
    fila1.pack(fill=X, pady=(8, 4))
    ttk.Label(fila1, text="Grupo:", font=("Segoe UI", 15, "bold")
              ).pack(side=LEFT, padx=(0, 6))
    grupo_combo = ttk.Combobox(fila1, state="readonly", width=20,
                               font=("Segoe UI", 15))
    grupo_combo.pack(side=LEFT)
    info_grupo = ttk.Label(fila1, text="", font=("Segoe UI", 13),
                           foreground="#566573")
    info_grupo.pack(side=LEFT, padx=10)
    grupos = {}

    fila1b = ttk.Frame(main)
    fila1b.pack(fill=X, pady=(0, 4))
    ttk.Label(fila1b, text="o un solo producto:",
              font=("Segoe UI", 15, "bold")).pack(side=LEFT, padx=(0, 6))
    prod_entry = ttk.Entry(fila1b, font=("Segoe UI", 15), width=30)
    prod_entry.pack(side=LEFT)
    prod_chip = ttk.Label(fila1b, text="", font=("Segoe UI", 14, "bold"),
                          foreground="#1e8449")
    prod_chip.pack(side=LEFT, padx=10)
    prod_quitar = ttk.Button(fila1b, text="✕ Volver al grupo",
                             bootstyle="secondary-outline")
    prod_res = ttk.Treeview(
        main, columns=("nombre", "precio", "stock"), show="headings",
        height=5, selectmode="browse", style="Estad.Treeview")
    for col, texto, ancho, anchor in (("nombre", "Producto", 520, "w"),
                                      ("precio", "Precio", 120, "center"),
                                      ("stock", "Stock", 100, "center")):
        prod_res.heading(col, text=texto, anchor="center")
        prod_res.column(col, width=ancho, anchor=anchor)
    prod_cache = {}

    def cargar_grupos(seleccionar: int = None):
        grupos.clear()
        for g in db.get_grupos():
            grupos[g['nombre']] = g
        nombres = list(grupos)
        grupo_combo.configure(values=nombres)
        if seleccionar is not None:
            for n, g in grupos.items():
                if g['id'] == seleccionar:
                    grupo_combo.set(n)
        elif nombres and grupo_combo.get() not in grupos:
            grupo_combo.set(nombres[0])
        elif not nombres:
            grupo_combo.set("")
        actualizar()

    def grupo_actual():
        return grupos.get(grupo_combo.get())

    def nuevo():
        nombre = simpledialog.askstring(
            "Nuevo grupo", "Nombre del grupo (ej: Pan, Facturas, Leche):",
            parent=dialog)
        if not nombre:
            return
        try:
            gid = db.add_grupo(nombre)
        except ValueError as e:
            messagebox.showerror("Error", str(e), parent=dialog)
            return
        except Exception:
            messagebox.showerror(
                "Error", "Ya hay un grupo con ese nombre.", parent=dialog)
            return
        _editar_productos_grupo(dialog, gid, " ".join(nombre.split()))
        estado['producto'] = None
        cargar_grupos(gid)

    def editar():
        g = grupo_actual()
        if not g:
            messagebox.showwarning(
                "Grupo", "Primero creá un grupo con «Nuevo grupo».",
                parent=dialog)
            return
        _editar_productos_grupo(dialog, g['id'], g['nombre'])
        cargar_grupos(g['id'])

    def borrar():
        g = grupo_actual()
        if not g:
            return
        if messagebox.askyesno(
                "Borrar grupo",
                f"¿Borrar el grupo «{g['nombre']}»?\n\nLos productos y las "
                "ventas no se tocan, solo se saca el grupo.", parent=dialog):
            db.delete_grupo(g['id'])
            cargar_grupos()

    ttk.Button(fila1, text="➕ Nuevo grupo", bootstyle="success",
               command=nuevo).pack(side=LEFT, padx=(0, 6))
    ttk.Button(fila1, text="✏ Productos del grupo", bootstyle="secondary",
               command=editar).pack(side=LEFT, padx=(0, 6))
    ttk.Button(fila1, text="Borrar grupo", bootstyle="danger-outline",
               command=borrar).pack(side=LEFT)
    grupo_combo.bind('<<ComboboxSelected>>', lambda e: volver_al_grupo())

    # --- buscador de un producto suelto ---
    def ocultar_resultados():
        prod_res.pack_forget()

    def buscar_producto(event=None):
        if event is not None and event.keysym in ('Down', 'Up', 'Return',
                                                  'Escape'):
            return
        for i in prod_res.get_children():
            prod_res.delete(i)
        prod_cache.clear()
        texto = prod_entry.get().strip()
        if len(texto) < 2:
            ocultar_resultados()
            return
        for p in db.buscar_productos(texto, 40):
            prod_cache[str(p['id'])] = p
            prod_res.insert('', END, iid=str(p['id']), values=(
                p['name'], _texto_precio(p), _texto_stock(p)))
        if prod_cache:
            prod_res.pack(fill=X, pady=(0, 6), after=fila1b)
            prod_res.selection_set(prod_res.get_children()[0])
        else:
            ocultar_resultados()

    def elegir_producto(event=None):
        sel = prod_res.selection()
        if not sel:
            return "break"
        estado['producto'] = prod_cache.get(sel[0])
        ocultar_resultados()
        prod_entry.delete(0, 'end')
        p = estado['producto']
        prod_chip.configure(text=f"Mirando: {p['name']}")
        prod_quitar.pack(side=LEFT)
        actualizar()
        return "break"

    def volver_al_grupo(event=None):
        estado['producto'] = None
        prod_chip.configure(text="")
        prod_quitar.pack_forget()
        ocultar_resultados()
        actualizar()
    prod_quitar.configure(command=volver_al_grupo)

    prod_entry.bind('<KeyRelease>', buscar_producto)
    prod_entry.bind('<Down>', lambda e: (prod_res.focus_set(), "break")[-1])
    prod_entry.bind('<Return>', elegir_producto)
    prod_entry.bind('<Escape>', lambda e: (ocultar_resultados(), "break")[-1])
    prod_res.bind('<Double-1>', elegir_producto)
    prod_res.bind('<Return>', elegir_producto)

    # --- período ---
    fila2 = ttk.Frame(main)
    fila2.pack(fill=X, pady=(0, 8))
    ttk.Label(fila2, text="Desde:", font=("Segoe UI", 15, "bold")
              ).pack(side=LEFT, padx=(0, 6))
    desde_var, hasta_var = tk.StringVar(), tk.StringVar()
    desde_e = ttk.DateEntry(fila2, dateformat='%d/%m/%Y', width=11,
                            bootstyle="primary", firstweekday=0)
    desde_e.entry.configure(textvariable=desde_var, font=("Segoe UI", 15))
    desde_e.pack(side=LEFT, padx=(0, 14))
    ttk.Label(fila2, text="Hasta:", font=("Segoe UI", 15, "bold")
              ).pack(side=LEFT, padx=(0, 6))
    hasta_e = ttk.DateEntry(fila2, dateformat='%d/%m/%Y', width=11,
                            bootstyle="primary", firstweekday=0)
    hasta_e.entry.configure(textvariable=hasta_var, font=("Segoe UI", 15))
    hasta_e.pack(side=LEFT, padx=(0, 14))

    def poner(d1: date, d2: date):
        desde_var.set(d1.strftime('%d/%m/%Y'))
        hasta_var.set(d2.strftime('%d/%m/%Y'))
        actualizar()

    def atajo(nombre):
        hoy = date.today()
        lunes = hoy - timedelta(days=hoy.weekday())
        if nombre == 'hoy':
            poner(hoy, hoy)
        elif nombre == 'semana':
            poner(lunes, hoy)
        elif nombre == 'semana_pasada':
            poner(lunes - timedelta(days=7), lunes - timedelta(days=1))
        elif nombre == 'mes':
            poner(hoy.replace(day=1), hoy)
        elif nombre == '30':
            poner(hoy - timedelta(days=29), hoy)

    for texto, clave in (("Hoy", 'hoy'), ("Esta semana", 'semana'),
                         ("Semana pasada", 'semana_pasada'),
                         ("Este mes", 'mes'), ("30 días", '30')):
        ttk.Button(fila2, text=texto, bootstyle="secondary-outline",
                   command=lambda c=clave: atajo(c)).pack(side=LEFT, padx=(0, 6))

    # --- tarjetas ---
    tarjetas = ttk.Frame(main)
    tarjetas.pack(fill=X, pady=(0, 8))
    kpis = {}
    for clave, titulo in (('total', "Total vendido"),
                          ('promedio', "Promedio por día abierto"),
                          ('mejor', "Mejor día"), ('peor', "Día más flojo")):
        t = ttk.Frame(tarjetas, bootstyle="light", padding=10)
        t.pack(side=LEFT, fill=BOTH, expand=True, padx=(0, 8))
        ttk.Label(t, text=titulo, font=("Segoe UI", 13)).pack(anchor=W)
        valor = ttk.Label(t, text="—", font=("Segoe UI", 20, "bold"))
        valor.pack(anchor=W)
        sub = ttk.Label(t, text="", font=("Segoe UI", 12),
                        foreground="#566573")
        sub.pack(anchor=W)
        comp = ttk.Label(t, text="", font=("Segoe UI", 12, "bold"))
        comp.pack(anchor=W)
        kpis[clave] = (valor, sub, comp)

    # --- gráfico de barras por día ---
    ttk.Label(main, text="Cuánto se vendió cada día",
              font=("Segoe UI", 15, "bold")).pack(anchor=W)
    canvas = tk.Canvas(main, height=150, bg="white", highlightthickness=1,
                       highlightbackground="#d5dbdb")
    canvas.pack(fill=X, pady=(2, 8))

    # --- tablas ---
    tablas = ttk.Frame(main)
    tablas.pack(fill=BOTH, expand=True)

    izq = ttk.Frame(tablas)
    izq.pack(side=LEFT, fill=BOTH, expand=True, padx=(0, 10))
    ttk.Label(izq, text="Por día de la semana (promedio)",
              font=("Segoe UI", 15, "bold")).pack(anchor=W)
    sem_dia = ttk.Treeview(
        izq, columns=("dia", "prom", "dias", "mejor", "peor"),
        show="headings", height=7, selectmode="none",
        style="Estad.Treeview")
    for col, texto, ancho in (("dia", "Día", 110), ("prom", "Promedio", 100),
                              ("dias", "Días", 55), ("mejor", "Mejor", 90),
                              ("peor", "Más flojo", 90)):
        sem_dia.heading(col, text=texto, anchor="center")
        sem_dia.column(col, width=ancho, anchor="center")
    sem_dia.pack(fill=X)
    sem_dia.tag_configure('mejor', foreground='#1e8449')
    sem_dia.tag_configure('peor', foreground='#c0392b')

    der = ttk.Frame(tablas)
    der.pack(side=LEFT, fill=BOTH, expand=True)
    cuaderno = ttk.Notebook(der)
    cuaderno.pack(fill=BOTH, expand=True)

    pag_sem = ttk.Frame(cuaderno)
    sem_tree = ttk.Treeview(
        pag_sem, columns=("semana", "cant", "dias", "vs", "monto"),
        show="headings", height=7, selectmode="none",
        style="Estad.Treeview")
    for col, texto, ancho in (("semana", "Semana", 150), ("cant", "Vendido", 100),
                              ("dias", "Días", 55), ("vs", "vs anterior", 110),
                              ("monto", "En pesos", 100)):
        sem_tree.heading(col, text=texto, anchor="center")
        sem_tree.column(col, width=ancho, anchor="center")
    sb = ttk.Scrollbar(pag_sem, orient=VERTICAL, command=sem_tree.yview)
    sem_tree.configure(yscrollcommand=sb.set)
    sem_tree.pack(side=LEFT, fill=BOTH, expand=True)
    sb.pack(side=LEFT, fill=Y)
    sem_tree.tag_configure('sube', foreground='#1e8449')
    sem_tree.tag_configure('baja', foreground='#c0392b')
    cuaderno.add(pag_sem, text="  Por semana  ")

    pag_prod = ttk.Frame(cuaderno)
    prod_tree = ttk.Treeview(
        pag_prod, columns=("producto", "cant", "pct", "monto"),
        show="headings", height=7, selectmode="none",
        style="Estad.Treeview")
    for col, texto, ancho, anchor in (("producto", "Producto", 230, "w"),
                                      ("cant", "Vendido", 100, "center"),
                                      ("pct", "% total", 90, "center"),
                                      ("monto", "En pesos", 100, "center")):
        prod_tree.heading(col, text=texto, anchor="center")
        prod_tree.column(col, width=ancho, anchor=anchor)
    sb2 = ttk.Scrollbar(pag_prod, orient=VERTICAL, command=prod_tree.yview)
    prod_tree.configure(yscrollcommand=sb2.set)
    prod_tree.pack(side=LEFT, fill=BOTH, expand=True)
    sb2.pack(side=LEFT, fill=Y)
    cuaderno.add(pag_prod, text="  Por producto  ")

    aviso = ttk.Label(main, text="", font=("Segoe UI", 13),
                      foreground="#566573", wraplength=1100)
    aviso.pack(anchor=W, pady=(6, 0))

    pie = ttk.Frame(main)
    pie.pack(fill=X, pady=(8, 0))
    ttk.Button(pie, text="Cerrar", bootstyle="secondary",
               command=dialog.destroy).pack(side=RIGHT)
    exportar_btn = ttk.Button(pie, text="📊 Exportar Excel",
                              bootstyle="success")
    exportar_btn.pack(side=RIGHT, padx=(0, 8))

    # ------------------------------------------------------------------
    def leer_periodo():
        try:
            d1 = datetime.strptime(desde_var.get().strip(), '%d/%m/%Y').date()
            d2 = datetime.strptime(hasta_var.get().strip(), '%d/%m/%Y').date()
        except ValueError:
            return None
        if d2 < d1 or (d2 - d1).days > 400:
            return None
        return d1, d2

    def dibujar(dias, unidad):
        canvas.delete('all')
        canvas.update_idletasks()
        ancho = max(canvas.winfo_width(), 600)
        alto = int(canvas.cget('height'))
        if not dias:
            return
        maximo = max((d['cantidad'] for d in dias), default=0) or 1
        margen_i, margen_s, margen_b = 10, 18, 34
        paso = (ancho - margen_i * 2) / len(dias)
        barra = max(min(paso * 0.7, 40), 2)
        base = alto - margen_b
        for i, d in enumerate(dias):
            x = margen_i + paso * i + (paso - barra) / 2
            h = (base - margen_s) * d['cantidad'] / maximo
            if not d['abierto']:
                canvas.create_rectangle(x, base - 3, x + barra, base,
                                        fill="#d5dbdb", outline="")
            else:
                color = "#2e86c1" if d['dia_semana'] < 6 else "#e67e22"
                canvas.create_rectangle(x, base - h, x + barra, base,
                                        fill=color, outline="")
                if paso >= 26 and d['cantidad'] > 0:
                    canvas.create_text(
                        x + barra / 2, base - h - 8,
                        text=formato_cantidad(d['cantidad'], unidad)
                        .replace(' kg', 'k'), font=("Segoe UI", 8))
            cada = 1 if paso >= 22 else (2 if paso >= 12 else 7)
            if i % cada == 0:
                f = date.fromisoformat(d['fecha'])
                etiqueta = (f"{'LMXJVSD'[d['dia_semana']]}\n{f.day}"
                            if paso >= 22 else f"{f.day}/{f.month}")
                canvas.create_text(x + barra / 2, base + 16, text=etiqueta,
                                   font=("Segoe UI", 9), fill="#566573")
        canvas.create_line(margen_i, base, ancho - margen_i, base,
                           fill="#aeb6bf")

    def ids_actuales():
        """(ids de producto, nombre a mostrar) de lo que se está mirando."""
        if estado['producto']:
            return [estado['producto']['id']], estado['producto']['name']
        g = grupo_actual()
        if not g:
            return [], ''
        return [p['id'] for p in db.get_productos_grupo(g['id'])], g['nombre']

    def comparacion(clave, texto_var, referencia, ant_texto):
        _, _, comp = kpis[clave]
        if texto_var is None:
            comp.configure(text="")
            return
        comp.configure(
            text=f"{'▲' if texto_var >= 0 else '▼'} {texto_var:+.0f}% {ant_texto}",
            foreground="#1e8449" if texto_var >= 0 else "#c0392b")

    def actualizar(*_):
        ids, nombre = ids_actuales()
        estado['nombre'] = nombre
        for t in (sem_dia, sem_tree, prod_tree):
            for i in t.get_children():
                t.delete(i)
        canvas.delete('all')
        for valor, sub, comp in kpis.values():
            valor.configure(text="—")
            sub.configure(text="")
            comp.configure(text="")
        exportar_btn.configure(state="disabled")
        g = grupo_actual()
        info_grupo.configure(
            text="" if estado['producto'] or not g
            else f"{g['productos']} productos")
        if not ids:
            aviso.configure(
                text="Elegí un grupo, o buscá un producto arriba. Si todavía "
                     "no hay grupos, tocá «Nuevo grupo», ponele un nombre "
                     "(ej: Pan) y elegí qué productos lo forman."
                if not estado['producto'] else "")
            if g and not estado['producto']:
                aviso.configure(
                    text=f"El grupo «{g['nombre']}» no tiene productos: "
                         "tocá «Productos del grupo» para agregarlos.")
            return
        periodo = leer_periodo()
        if periodo is None:
            aviso.configure(
                text="Revisá las fechas: «Hasta» tiene que ser igual o "
                     "posterior a «Desde» (máximo 400 días).")
            return
        d1, d2 = periodo
        filas, abiertos, unidad, desglose = db.get_ventas_productos(
            ids, d1.isoformat(), d2.isoformat())
        r = calcular(filas, abiertos, d1.isoformat(), d2.isoformat())
        estado.update(resultado=r, unidad=unidad, desglose=desglose)
        t = r['totales']
        fmt = lambda v, prom=False: formato_cantidad(v, unidad, prom)

        # contra el período anterior de la misma duración
        dias_n = (d2 - d1).days + 1
        p2, p1 = d1 - timedelta(days=1), d1 - timedelta(days=dias_n)
        filas_a, abiertos_a, _, _ = db.get_ventas_productos(
            ids, p1.isoformat(), p2.isoformat())
        ra = calcular(filas_a, abiertos_a, p1.isoformat(), p2.isoformat())
        ta = ra['totales']
        hay_anterior = ta['dias_abiertos'] > 0
        ant_texto = ("vs el día anterior" if dias_n == 1
                     else f"vs los {dias_n} días anteriores")

        kpis['total'][0].configure(text=fmt(t['cantidad']))
        kpis['total'][1].configure(
            text=(money(t['monto']) if owner_lock.unlocked else "$ ••••")
            + (" · 1 día abierto" if t['dias_abiertos'] == 1
               else f" · {t['dias_abiertos']} días abiertos"))
        comparacion('total', variacion(t['cantidad'], ta['cantidad'])
                    if hay_anterior else None, None, ant_texto)
        kpis['promedio'][0].configure(text=fmt(t['promedio'], True))
        kpis['promedio'][1].configure(text="por día con el local abierto")
        comparacion('promedio', variacion(t['promedio'], ta['promedio'])
                    if hay_anterior else None, None, ant_texto)
        # Mejor y peor día: qué día fue, cuánto se vendió y cuánto se
        # aparta del promedio de los días abiertos.
        sin_ventas = [d for d in r['dias'] if d['abierto'] and d['cantidad'] <= 0]
        for clave, dia in (('mejor', t['mejor']), ('peor', t['peor'])):
            valor, sub, comp = kpis[clave]
            if not dia:
                continue
            valor.configure(text=texto_dia(dia['fecha']))
            if dia['cantidad'] <= 0:
                sub.configure(text="No se vendió nada" + (
                    f" · {len(sin_ventas)} días así" if len(sin_ventas) > 1
                    else ""))
                comp.configure(text="")
                continue
            sub.configure(text=fmt(dia['cantidad']))
            dif = variacion(dia['cantidad'], t['promedio'])
            if dif is None or len(r['dias']) < 2 or t['dias_abiertos'] < 2:
                comp.configure(text="")
            else:
                comp.configure(
                    text=f"{abs(dif):.0f}% {'sobre' if dif >= 0 else 'bajo'} "
                         "el promedio",
                    foreground="#1e8449" if dif >= 0 else "#c0392b")

        for s in r['semana_dia']:
            sem_dia.insert('', END, values=(
                s['dia'], fmt(s['promedio'], True) if s['dias'] else "—",
                s['dias'], fmt(s['mejor']) if s['dias'] else "—",
                fmt(s['peor']) if s['dias'] else "—"),
                tags=(s['marca'],) if s['marca'] else ())
        for s in reversed(r['semanas']):
            f1, f2 = date.fromisoformat(s['desde']), date.fromisoformat(s['hasta'])
            v = s['variacion']
            sem_tree.insert('', END, values=(
                f"{f1.strftime('%d/%m')} al {f2.strftime('%d/%m')}"
                + ("" if s['completa'] else " *"),
                fmt(s['cantidad']), s['dias_abiertos'],
                "—" if v is None else f"{v:+.0f}%",
                money(s['monto']) if owner_lock.unlocked else "$ ••••"),
                tags=(() if v is None else ('sube' if v >= 0 else 'baja',)))
        suma = sum(float(x['cantidad']) for x in desglose) or 1
        for x in desglose:
            prod_tree.insert('', END, values=(
                x['nombre'], formato_cantidad(float(x['cantidad']), x['unidad']),
                f"{float(x['cantidad']) / suma * 100:.0f}%",
                money(x['monto']) if owner_lock.unlocked else "$ ••••"))
        dibujar(r['dias'], unidad)
        notas = ["Barras celestes: lunes a sábado · naranja: domingo · "
                 "gris: día sin ventas (local cerrado, no cuenta en los "
                 "promedios)."]
        if any(not s['completa'] for s in r['semanas']):
            notas.append("* Semana incompleta: no se compara con la anterior.")
        if unidad == 'mixto':
            notas.append("Mezcla productos por kilo y por unidad: los "
                         "números suman las dos cosas.")
        if not hay_anterior:
            notas.append("No hay ventas en el período anterior para comparar.")
        aviso.configure(text="  ".join(notas))
        exportar_btn.configure(state="normal")

    def exportar():
        from ..services.export_service import ExportService
        r = estado['resultado']
        periodo = leer_periodo()
        if not (r and estado['nombre'] and periodo):
            return
        try:
            ruta = ExportService().export_estadistica_grupo(
                estado['nombre'], periodo[0].isoformat(),
                periodo[1].isoformat(), r, estado['unidad'])
            if messagebox.askyesno(
                    "Excel generado", f"Archivo generado:\n{ruta}\n\n"
                    "¿Querés abrirlo?", parent=dialog):
                os.startfile(ruta)
        except Exception as e:
            messagebox.showerror(
                "Error", f"No se pudo exportar:\n{e}", parent=dialog)
    exportar_btn.configure(command=exportar)

    dialog.bind('<Escape>', lambda e: dialog.destroy())
    hoy = date.today()
    desde_var.set((hoy - timedelta(days=29)).strftime('%d/%m/%Y'))
    hasta_var.set(hoy.strftime('%d/%m/%Y'))
    for e in (desde_e.entry, hasta_e.entry):
        e.bind('<Return>', actualizar)
    desde_e.bind('<<DateEntrySelected>>', actualizar)
    hasta_e.bind('<<DateEntrySelected>>', actualizar)
    dialog.after(150, lambda: cargar_grupos())
    fix_label_backgrounds(dialog)
