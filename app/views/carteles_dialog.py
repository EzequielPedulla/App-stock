"""Pantalla de carteles de precio: se eligen productos, se ajusta el nombre
que va en el cartel y se genera un PDF listo para imprimir y pegar en los
estantes."""

import os
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path

import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from tkinter import messagebox

from ..models.database import Database
from ..services import carteles_service as cs
from .cliente_dialogs import _centrar
from .estilos import es_compacto

AZUL = '#112f88'
NARANJA = '#ff9f1c'
ROJO = '#c0392b'
AMARILLO = '#ffd60a'


from ..utils import numero_monto

def show_carteles_dialog(parent) -> None:
    db = Database()
    nombres_guardados = db.get_nombres_cartel()
    items = []                      # carteles elegidos
    resultados = {}                 # productos mostrados en la búsqueda

    dialog = ttk.Toplevel(parent)
    dialog.title("Carteles de precio")
    dialog.geometry("1180x800")
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.grab_set()
    _centrar(dialog)

    main = ttk.Frame(dialog, padding=18)
    main.pack(fill=BOTH, expand=True)

    ttk.Label(main, text="🏷 Carteles de precio",
              font=("Segoe UI", 23, "bold")).pack(anchor=W, pady=(0, 10))

    # ---------- barra de abajo (se arma primero para que quede abajo) ----------
    barra = ttk.Frame(main)
    barra.pack(side=BOTTOM, fill=X, pady=(12, 0))

    cuerpo = ttk.Frame(main)
    cuerpo.pack(fill=BOTH, expand=True)

    # ---------- izquierda: buscar ----------
    izq = ttk.Frame(cuerpo)
    izq.pack(side=LEFT, fill=BOTH, padx=(0, 16))
    ttk.Label(izq, text="1. Buscá los productos", font=("Segoe UI", 17, "bold"),
              foreground="#2c3e50").pack(anchor=W, pady=(0, 6))
    buscar_var = tk.StringVar()
    buscar = ttk.Entry(izq, textvariable=buscar_var, font=("Segoe UI", 16))
    buscar.pack(fill=X, pady=(0, 6))
    buscar.focus()
    ttk.Label(izq, text="Nombre o código · ↓ ↑ para moverte · Enter agrega",
              font=("Segoe UI", 13), foreground="#566573").pack(anchor=W)

    tabla_izq = ttk.Frame(izq)
    tabla_izq.pack(fill=BOTH, expand=True, pady=(6, 8))
    res = ttk.Treeview(tabla_izq, columns=("nombre", "precio"), show="headings",
                       height=(6 if es_compacto(dialog) else 8), selectmode="browse")
    res.heading("nombre", text="Producto", anchor="center")
    res.heading("precio", text="Precio", anchor="center")
    res.column("nombre", width=330, anchor="w")
    res.column("precio", width=110, anchor="center")
    sb = ttk.Scrollbar(tabla_izq, orient=VERTICAL, command=res.yview)
    res.configure(yscrollcommand=sb.set)
    res.pack(side=LEFT, fill=BOTH, expand=True)
    sb.pack(side=RIGHT, fill=Y)
    fila_agregar = ttk.Frame(izq)
    fila_agregar.pack(fill=X)
    texto_btn = ttk.Button(fila_agregar, text="📝 Cartel de texto libre",
                           bootstyle="info-outline")
    texto_btn.pack(side=LEFT)
    agregar_btn = ttk.Button(fila_agregar, text="➕ Agregar", bootstyle="success")
    agregar_btn.pack(side=RIGHT)

    # ---------- derecha: lista de carteles + vista previa ----------
    der = ttk.Frame(cuerpo)
    der.pack(side=LEFT, fill=BOTH, expand=True)
    ttk.Label(der, text="2. Carteles a imprimir", font=("Segoe UI", 17, "bold"),
              foreground="#2c3e50").pack(anchor=W, pady=(0, 6))
    tabla_der = ttk.Frame(der)
    tabla_der.pack(fill=X)
    lista = ttk.Treeview(
        tabla_der, columns=("nombre", "precio", "copias", "promo"),
        show="headings", height=(3 if es_compacto(dialog) else 4),
        selectmode="browse")
    for col, texto, ancho, anchor in (("nombre", "Nombre en el cartel", 290, "w"),
                                      ("precio", "Precio", 90, "center"),
                                      ("copias", "Copias", 70, "center"),
                                      ("promo", "Promo", 130, "center")):
        lista.heading(col, text=texto, anchor="center")
        lista.column(col, width=ancho, anchor=anchor)
    sb2 = ttk.Scrollbar(tabla_der, orient=VERTICAL, command=lista.yview)
    lista.configure(yscrollcommand=sb2.set)
    lista.pack(side=LEFT, fill=X, expand=True)
    sb2.pack(side=RIGHT, fill=Y)

    botones = ttk.Frame(der)
    botones.pack(fill=X, pady=(8, 8))
    mas_btn = ttk.Button(botones, text="＋ Copia", bootstyle="secondary", width=8)
    menos_btn = ttk.Button(botones, text="－ Copia", bootstyle="secondary", width=8)
    oferta_btn = ttk.Button(botones, text="🔥 Oferta", bootstyle="warning-outline", width=10)
    promo_btn = ttk.Button(botones, text="🎯 Promo", bootstyle="warning", width=10)
    for b in (mas_btn, menos_btn, oferta_btn, promo_btn):
        b.pack(side=LEFT, padx=(0, 6))
    botones2 = ttk.Frame(der)
    botones2.pack(fill=X, pady=(0, 8))
    nombre_btn = ttk.Button(botones2, text="✏️ Cambiar nombre",
                            bootstyle="secondary-outline", width=18)
    quitar_btn = ttk.Button(botones2, text="🗑 Quitar de la lista",
                            bootstyle="danger-outline", width=18)
    nombre_btn.pack(side=LEFT, padx=(0, 6))
    quitar_btn.pack(side=LEFT)

    ttk.Label(der, text="Vista previa (aproximada)", font=("Segoe UI", 14),
              foreground="#566573").pack(anchor=W)
    prev = tk.Canvas(der, width=440, height=220, bg="#eef1f5",
                     highlightthickness=0)
    prev.pack(anchor=W, pady=(4, 0))

    # ---------- barra de abajo ----------
    ttk.Label(barra, text="Tamaño:", font=("Segoe UI", 16, "bold")).pack(side=LEFT)
    tamano_combo = ttk.Combobox(barra, values=list(cs.TAMANOS), state="readonly",
                                width=20, font=("Segoe UI", 15))
    tamano_combo.set('Mediano (8 por hoja)')
    tamano_combo.pack(side=LEFT, padx=(8, 18))
    ttk.Label(barra, text="Color:", font=("Segoe UI", 16, "bold")).pack(side=LEFT)
    estilo_combo = ttk.Combobox(barra, values=list(cs.ESTILOS), state="readonly",
                                width=10, font=("Segoe UI", 15))
    estilo_combo.set('Amarillo')
    estilo_combo.pack(side=LEFT, padx=(8, 18))
    resumen = ttk.Label(barra, text="", font=("Segoe UI", 15),
                        foreground="#2c3e50")
    resumen.pack(side=LEFT)
    generar_btn = ttk.Button(barra, text="🖨 Generar PDF", bootstyle="success")
    generar_btn.pack(side=RIGHT)
    ttk.Button(barra, text="Cerrar", bootstyle="secondary",
               command=dialog.destroy).pack(side=RIGHT, padx=(0, 10))
    estado = ttk.Label(main, text="", font=("Segoe UI", 14, "bold"),
                       foreground="#1e8449")
    estado.pack(side=BOTTOM, anchor=W)

    # ---------------- lógica ----------------

    def cargar_resultados(*_):
        for i in res.get_children():
            res.delete(i)
        resultados.clear()
        for p in db.buscar_productos(buscar_var.get(), limite=150):
            resultados[p['id']] = p
            res.insert('', END, iid=str(p['id']), values=(
                p['name'], cs.formatear_precio(p['price'])))
        hijos = res.get_children()
        if hijos:
            res.selection_set(hijos[0])
            res.focus(hijos[0])

    def resumen_promo(it):
        promo = it.get('promo') or {}
        tipo = promo.get('tipo', 'Normal')
        if tipo == 'Descuento':
            return f"{cs._pct(float(promo.get('porcentaje') or 0))}% OFF"
        if tipo == 'Pack':
            return f"{promo.get('cantidad')} x ${cs.formatear_precio(promo.get('total') or 0)}"
        if tipo == 'Texto libre':
            return "📝 Texto"
        if tipo in ('2x1', '3x2'):
            return tipo
        return "🔥 Oferta" if it['oferta'] else "—"

    def seleccionado_item():
        sel = lista.selection()
        if not sel:
            return None
        return next((it for it in items if str(it['id']) == sel[0]), None)

    def refrescar(seleccionar=None):
        actual = seleccionar or (lista.selection()[0] if lista.selection() else None)
        for i in lista.get_children():
            lista.delete(i)
        for it in items:
            lista.insert('', END, iid=str(it['id']), values=(
                it['nombre'],
                cs.formatear_precio(it['precio']) if it['precio'] else "—",
                it['copias'], resumen_promo(it)))
        if actual and lista.exists(str(actual)):
            lista.selection_set(str(actual))
        total = sum(it['copias'] for it in items)
        hojas = cs.hojas_necesarias(items, tamano_combo.get())
        resumen.configure(
            text=f"{total} cartel{'es' if total != 1 else ''} · "
                 f"{hojas} hoja{'s' if hojas != 1 else ''}" if items else
                 "Sin productos todavía")
        dibujar_previa()

    def agregar(event=None):
        sel = res.selection()
        if not sel:
            return "break"
        p = resultados[int(sel[0])]
        existente = next((it for it in items if it['id'] == p['id']), None)
        if existente:
            existente['copias'] += 1
        else:
            items.append({
                'id': p['id'],
                'nombre': nombres_guardados.get(p['id'])
                or cs.nombre_para_cartel(p['name']),
                'precio': float(p['price']), 'copias': 1, 'oferta': False,
                'promo': None, 'leyenda': ''})
        estado.configure(text="")
        refrescar(p['id'])
        return "break"

    def cambiar_copias(delta):
        it = seleccionado_item()
        if it:
            it['copias'] = max(1, min(99, it['copias'] + delta))
            refrescar(it['id'])

    def alternar_oferta():
        it = seleccionado_item()
        if it:
            it['oferta'] = not it['oferta']
            refrescar(it['id'])

    def quitar(event=None):
        it = seleccionado_item()
        if it:
            items.remove(it)
            refrescar()
        return "break"

    def editar_nombre(event=None):
        it = seleccionado_item()
        if not it:
            return
        if (it.get('promo') or {}).get('tipo') == 'Texto libre':
            editar_texto_libre(it)
            return
        d = ttk.Toplevel(dialog)
        d.title("Nombre en el cartel")
        d.geometry("700x300")
        d.resizable(False, False)
        d.transient(dialog)
        d.grab_set()
        _centrar(d)
        f = ttk.Frame(d, padding=22)
        f.pack(fill=BOTH, expand=True)
        ttk.Label(f, text="Nombre que se imprime en el cartel",
                  font=("Segoe UI", 18, "bold")).pack(anchor=W, pady=(0, 6))
        ttk.Label(f, text="Se recuerda para la próxima vez. No cambia el "
                  "nombre del producto en el inventario.",
                  font=("Segoe UI", 13), foreground="#566573").pack(anchor=W)
        e = ttk.Entry(f, font=("Segoe UI", 18))
        e.insert(0, it['nombre'])
        e.pack(fill=X, pady=14)
        e.focus()
        e.select_range(0, 'end')

        def guardar(ev=None):
            nuevo = e.get().strip()
            if nuevo:
                it['nombre'] = nuevo
                nombres_guardados[it['id']] = nuevo
                db.set_nombre_cartel(it['id'], nuevo)
                refrescar(it['id'])
            d.destroy()
            return "break"
        fila = ttk.Frame(f)
        fila.pack(side=BOTTOM, fill=X)
        ttk.Button(fila, text="Guardar (Enter)", bootstyle="success",
                   command=guardar).pack(side=RIGHT, padx=(8, 0))
        ttk.Button(fila, text="Cancelar (Esc)", bootstyle="secondary",
                   command=d.destroy).pack(side=RIGHT)
        d.bind('<Return>', guardar)
        d.bind('<Escape>', lambda ev: d.destroy())

    def dibujar_previa():
        """Dibuja un cartel de ejemplo con el producto seleccionado (o el
        primero de la lista), con las mismas partes que el PDF."""
        prev.delete('all')
        it = seleccionado_item() or (items[0] if items else None)
        if not it:
            prev.create_text(220, 110, text="Acá vas a ver cómo queda",
                             font=("Segoe UI", 15), fill="#7b8794")
            return
        d = cs.partes_cartel(it)
        w, h = 440, 220
        fondo, num_color, signo_color, marco = (
            cs.ESTILO_OFERTA if d['oferta'] else cs.ESTILOS[estilo_combo.get()])
        prev.create_rectangle(8, 8, w - 8, h - 8, fill="white", outline=marco,
                              width=3)
        top = 16
        if d['franja']:
            prev.create_rectangle(20, top, w - 20, top + 26, fill=AMARILLO,
                                  outline=AMARILLO)
            prev.create_text(w / 2, top + 13, text="OFERTA", fill=ROJO,
                             font=("Segoe UI", 14, "bold"))
            top += 32
        ley = d['leyenda']
        y_ley = h - 22
        bloque_y1 = 100 if not ley else 98
        bloque_y2 = h - 20 - (22 if ley else 0)
        if ley:
            prev.create_text(w / 2, h - 22, text=ley, fill="#333333",
                             font=("Segoe UI", 11, "bold"))
        nombre = d['nombre']
        if nombre.strip():
            tam = 22 if len(nombre) <= 20 else 17 if len(nombre) <= 34 else 13
            prev.create_text(w / 2, (top + bloque_y1) / 2, text=nombre,
                             width=w - 50, font=("Segoe UI", tam, "bold"),
                             fill="#111111", justify="center")
        prev.create_rectangle(20, bloque_y1, w - 20, bloque_y2, fill=fondo,
                              outline=fondo)
        y1, y2 = bloque_y1 + 4, bloque_y2 - 4
        if d['top']:
            prev.create_text(w / 2, y1 + 11, text=d['top'], fill=signo_color,
                             font=("Segoe UI", 15, "bold"))
            y1 += 24
        if d['bottom']:
            prev.create_text(w / 2, y2 - 10, text=d['bottom'], fill=num_color,
                             font=("Segoe UI", 12, "bold"))
            y2 -= 22
        tipo, valor = d['big']
        ancho_max = (w - 40) * 0.9
        alto_max = (y2 - y1) * 0.95
        tam_px = 80
        if tipo == 'precio':
            texto = cs.formatear_precio(valor)
            while tam_px > 14:
                f = tkfont.Font(family="Segoe UI", size=-tam_px, weight="bold")
                if f.measure("$") + f.measure(texto) <= ancho_max and tam_px <= alto_max:
                    break
                tam_px -= 2
            x0 = (w - f.measure("$") - f.measure(texto)) / 2
            yc = (y1 + y2) / 2
            prev.create_text(x0, yc, text="$", anchor="w", fill=signo_color, font=f)
            prev.create_text(x0 + f.measure("$"), yc, text=texto, anchor="w",
                             fill=num_color, font=f)
        else:
            while tam_px > 12:
                f = tkfont.Font(family="Segoe UI", size=-tam_px, weight="bold")
                if f.measure(valor) <= ancho_max and tam_px <= alto_max:
                    break
                tam_px -= 2
            prev.create_text(w / 2, (y1 + y2) / 2, text=valor, fill=num_color,
                             font=f, width=ancho_max, justify="center")

    def configurar_promo(event=None):
        """Elegir el tipo de promoción del cartel seleccionado."""
        it = seleccionado_item()
        if not it:
            messagebox.showwarning("Elegí un cartel",
                                   "Seleccioná un cartel de la lista.",
                                   parent=dialog)
            return
        if (it.get('promo') or {}).get('tipo') == 'Texto libre':
            editar_texto_libre(it)
            return
        promo = it.get('promo') or {}
        d = ttk.Toplevel(dialog)
        d.title("Promoción")
        d.geometry("700x560")
        d.resizable(False, False)
        d.transient(dialog)
        d.grab_set()
        _centrar(d)
        f = ttk.Frame(d, padding=22)
        f.pack(fill=BOTH, expand=True)
        ttk.Label(f, text="🎯 Promoción del cartel", font=("Segoe UI", 19, "bold")
                  ).pack(anchor=W)
        ttk.Label(f, text=it['nombre'], font=("Segoe UI", 15),
                  foreground="#566573").pack(anchor=W, pady=(0, 10))

        ttk.Label(f, text="Tipo", font=("Segoe UI", 15)).pack(anchor=W)
        tipo_var = tk.StringVar(value=promo.get('tipo', 'Normal'))
        nombres = {'Normal': 'Sin promoción (precio normal)',
                   '2x1': '2x1', '3x2': '3x2',
                   'Descuento': 'Descuento en %  (ej. 20% OFF)',
                   'Pack': 'Pack  (llevando 6 por $X)'}
        inv = {v: k for k, v in nombres.items()}
        combo = ttk.Combobox(f, values=list(nombres.values()), state="readonly",
                             font=("Segoe UI", 16))
        combo.set(nombres.get(tipo_var.get(), nombres['Normal']))
        combo.pack(fill=X, pady=(0, 8))

        campos = ttk.Frame(f)
        campos.pack(fill=X)
        ttk.Label(campos, text="Porcentaje de descuento", font=("Segoe UI", 15)
                  ).grid(row=0, column=0, sticky=W)
        pct_e = ttk.Entry(campos, font=("Segoe UI", 16), width=10)
        pct_e.grid(row=1, column=0, sticky=W, pady=(0, 6))
        ttk.Label(campos, text="Cantidad del pack", font=("Segoe UI", 15)
                  ).grid(row=2, column=0, sticky=W)
        cant_e = ttk.Entry(campos, font=("Segoe UI", 16), width=10)
        cant_e.grid(row=3, column=0, sticky=W, pady=(0, 6))
        ttk.Label(campos, text="Precio total del pack ($)", font=("Segoe UI", 15)
                  ).grid(row=2, column=1, sticky=W, padx=(24, 0))
        total_e = ttk.Entry(campos, font=("Segoe UI", 16), width=14)
        total_e.grid(row=3, column=1, sticky=W, padx=(24, 0), pady=(0, 6))
        if promo.get('porcentaje'):
            pct_e.insert(0, f"{promo['porcentaje']:g}")
        if promo.get('cantidad'):
            cant_e.insert(0, str(promo['cantidad']))
        if promo.get('total'):
            total_e.insert(0, f"{promo['total']:g}")

        def actualizar(*_):
            t = inv.get(combo.get(), 'Normal')
            pct_e.configure(state='normal' if t == 'Descuento' else 'disabled')
            cant_e.configure(state='normal' if t == 'Pack' else 'disabled')
            total_e.configure(state='normal' if t == 'Pack' else 'disabled')
        combo.bind('<<ComboboxSelected>>', actualizar)
        actualizar()

        ttk.Label(f, text="Leyenda abajo (opcional)", font=("Segoe UI", 15)
                  ).pack(anchor=W, pady=(6, 0))
        ley_e = ttk.Entry(f, font=("Segoe UI", 16))
        ley_e.insert(0, it.get('leyenda', ''))
        ley_e.pack(fill=X)
        ttk.Label(f, text="Ej.: Válido hasta el 31/12 · Hasta agotar stock",
                  font=("Segoe UI", 13), foreground="#566573").pack(anchor=W)

        def guardar(ev=None):
            t = inv.get(combo.get(), 'Normal')
            try:
                if t == 'Descuento':
                    pct = float(pct_e.get().replace(',', '.'))
                    if not 0 < pct < 100:
                        raise ValueError
                    nueva = {'tipo': t, 'porcentaje': pct}
                elif t == 'Pack':
                    cant = int(cant_e.get())
                    total = numero_monto(total_e.get())
                    if cant < 2 or total <= 0:
                        raise ValueError
                    nueva = {'tipo': t, 'cantidad': cant, 'total': total}
                elif t in ('2x1', '3x2'):
                    nueva = {'tipo': t}
                else:
                    nueva = None
            except ValueError:
                messagebox.showerror(
                    "Revisá los datos",
                    "Completá bien los números de la promoción "
                    "(porcentaje entre 1 y 99; pack de 2 o más y su precio).",
                    parent=d)
                return "break"
            it['promo'] = nueva
            it['leyenda'] = ley_e.get().strip()
            d.destroy()
            refrescar(it['id'])
            return "break"
        fila = ttk.Frame(f)
        fila.pack(side=BOTTOM, fill=X)
        ttk.Button(fila, text="Aplicar (Enter)", bootstyle="success",
                   command=guardar).pack(side=RIGHT, padx=(8, 0))
        ttk.Button(fila, text="Cancelar (Esc)", bootstyle="secondary",
                   command=d.destroy).pack(side=RIGHT)
        d.bind('<Return>', guardar)
        d.bind('<Escape>', lambda ev: d.destroy())

    def editar_texto_libre(it=None):
        """Crear (it=None) o editar un cartel de texto libre, sin producto
        ni precio (ej. 'OFERTAS DE LA SEMANA')."""
        d = ttk.Toplevel(dialog)
        d.title("Cartel de texto libre")
        d.geometry("700x520")
        d.resizable(False, False)
        d.transient(dialog)
        d.grab_set()
        _centrar(d)
        f = ttk.Frame(d, padding=22)
        f.pack(fill=BOTH, expand=True)
        ttk.Label(f, text="📝 Cartel de texto libre", font=("Segoe UI", 19, "bold")
                  ).pack(anchor=W, pady=(0, 8))
        promo = (it or {}).get('promo') or {}
        ttk.Label(f, text="Título (arriba, opcional)", font=("Segoe UI", 15)
                  ).pack(anchor=W)
        tit_e = ttk.Entry(f, font=("Segoe UI", 16))
        tit_e.insert(0, promo.get('titulo', ''))
        tit_e.pack(fill=X, pady=(0, 8))
        ttk.Label(f, text="Texto grande *", font=("Segoe UI", 15)).pack(anchor=W)
        txt_e = ttk.Entry(f, font=("Segoe UI", 16))
        txt_e.insert(0, promo.get('texto', ''))
        txt_e.pack(fill=X, pady=(0, 8))
        ttk.Label(f, text="Leyenda abajo (opcional)", font=("Segoe UI", 15)
                  ).pack(anchor=W)
        ley_e = ttk.Entry(f, font=("Segoe UI", 16))
        ley_e.insert(0, (it or {}).get('leyenda', ''))
        ley_e.pack(fill=X)
        txt_e.focus()

        def guardar(ev=None):
            texto = txt_e.get().strip()
            if not texto:
                messagebox.showerror("Falta el texto",
                                     "Escribí el texto grande del cartel.",
                                     parent=d)
                return "break"
            datos = {'tipo': 'Texto libre', 'titulo': tit_e.get().strip(),
                     'texto': texto}
            if it is None:
                nuevo_id = -(len(items) + 1 + int(time.time()) % 100000)
                items.append({'id': nuevo_id, 'nombre': texto, 'precio': 0.0,
                              'copias': 1, 'oferta': False, 'promo': datos,
                              'leyenda': ley_e.get().strip()})
                d.destroy()
                refrescar(nuevo_id)
            else:
                it['promo'] = datos
                it['nombre'] = texto
                it['leyenda'] = ley_e.get().strip()
                d.destroy()
                refrescar(it['id'])
            return "break"
        fila = ttk.Frame(f)
        fila.pack(side=BOTTOM, fill=X)
        ttk.Button(fila, text="Guardar (Enter)", bootstyle="success",
                   command=guardar).pack(side=RIGHT, padx=(8, 0))
        ttk.Button(fila, text="Cancelar (Esc)", bootstyle="secondary",
                   command=d.destroy).pack(side=RIGHT)
        d.bind('<Return>', guardar)
        d.bind('<Escape>', lambda ev: d.destroy())

    def generar():
        if not items:
            messagebox.showwarning(
                "Sin productos", "Agregá al menos un producto a la lista.",
                parent=dialog)
            return
        try:
            ruta = cs.ruta_nueva(Path("reportes"))
            cs.generar_pdf(items, tamano_combo.get(), ruta, estilo_combo.get())
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo generar el PDF:\n{e}",
                                 parent=dialog)
            return
        estado.configure(text=f"✔ PDF generado: {ruta}")
        try:
            os.startfile(str(Path(ruta).resolve()))
        except Exception:
            messagebox.showinfo("Listo", f"El PDF quedó en:\n{ruta}",
                                parent=dialog)

    def mover_resultados(delta):
        hijos = res.get_children()
        if not hijos:
            return "break"
        sel = res.selection()
        idx = hijos.index(sel[0]) + delta if sel else 0
        idx = max(0, min(len(hijos) - 1, idx))
        res.selection_set(hijos[idx])
        res.see(hijos[idx])
        return "break"

    buscar_var.trace_add('write', cargar_resultados)
    buscar.bind('<Return>', agregar)
    buscar.bind('<Down>', lambda e: mover_resultados(1))
    buscar.bind('<Up>', lambda e: mover_resultados(-1))
    res.bind('<Double-1>', agregar)
    res.bind('<Return>', agregar)
    agregar_btn.configure(command=agregar)
    lista.bind('<<TreeviewSelect>>', lambda e: dibujar_previa())
    lista.bind('<Delete>', quitar)
    lista.bind('<Double-1>', editar_nombre)
    mas_btn.configure(command=lambda: cambiar_copias(1))
    menos_btn.configure(command=lambda: cambiar_copias(-1))
    oferta_btn.configure(command=alternar_oferta)
    promo_btn.configure(command=configurar_promo)
    texto_btn.configure(command=lambda: editar_texto_libre(None))
    nombre_btn.configure(command=editar_nombre)
    quitar_btn.configure(command=quitar)
    tamano_combo.bind('<<ComboboxSelected>>', lambda e: refrescar())
    estilo_combo.bind('<<ComboboxSelected>>', lambda e: dibujar_previa())
    generar_btn.configure(command=generar)
    dialog.bind('<Escape>', lambda e: dialog.destroy())

    cargar_resultados()
    refrescar()
