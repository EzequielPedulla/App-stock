"""Ajustes visuales compartidos."""

import locale
import re

import ttkbootstrap as ttk
from ttkbootstrap.localization import MessageCatalog, initialize_localities


def _descendientes(widget):
    for hijo in widget.winfo_children():
        yield hijo
        yield from _descendientes(hijo)


def fix_label_backgrounds(root) -> None:
    """Los ttk.Label sin estilo propio se pintan con fondo blanco aunque
    estén sobre una tarjeta gris (queda un parche blanco detrás del texto).
    Les pone el mismo fondo que el contenedor donde están."""
    estilo = ttk.Style()
    for w in _descendientes(root):
        if w.winfo_class() != 'TLabel':
            continue
        padre = w.nametowidget(w.winfo_parent())
        try:
            if 'style' in padre.keys():
                fondo = estilo.lookup(
                    str(padre.cget('style')) or padre.winfo_class(),
                    'background')
            else:
                fondo = padre.cget('bg')
        except Exception:
            continue
        if fondo:
            w.configure(background=fondo)


def configurar_idioma() -> None:
    """Pone en español los calendarios (nombres de meses y días) y los
    textos propios de ttkbootstrap. Hay que llamarla con la ventana
    principal ya creada."""
    for nombre in ('es_AR', 'es-AR', 'Spanish_Argentina.1252',
                   'Spanish_Spain.1252', 'es_ES', 'es'):
        try:
            locale.setlocale(locale.LC_TIME, nombre)
            break
        except locale.Error:
            continue
    initialize_localities()
    MessageCatalog.locale('es')
    # Los días de la semana del encabezado del calendario no vienen
    # traducidos en el catálogo de ttkbootstrap.
    for en, es in (('Mo', 'Lu'), ('Tu', 'Ma'), ('We', 'Mi'), ('Th', 'Ju'),
                   ('Fr', 'Vi'), ('Sa', 'Sá'), ('Su', 'Do')):
        MessageCatalog.set('es', en, es)


_icono_instalado = False


def instalar_icono_en_dialogos(ico) -> None:
    """Hace que todos los diálogos (Toplevel de ttkbootstrap) lleven el
    ícono de la app en vez del de ttkbootstrap. Se instala una sola vez."""
    global _icono_instalado
    if _icono_instalado or not ico.exists():
        return
    _icono_instalado = True
    original = ttk.Toplevel.__init__

    def con_icono(self, *args, **kwargs):
        original(self, *args, **kwargs)
        try:
            self.iconbitmap(str(ico))
        except Exception:
            pass
    ttk.Toplevel.__init__ = con_icono


def es_compacto(widget) -> bool:
    """True si la pantalla es chica (como el monitor del negocio): en ese
    caso las pantallas se acomodan para que nada quede cortado."""
    return widget.winfo_screenwidth() < 1500 or widget.winfo_screenheight() < 900


def compactar_arboles(root, factor: float = 0.55) -> None:
    """Achica el ancho pedido por cada columna de las tablas (Treeview) que
    hay dentro de `root`, dejando que se estiren para llenar el lugar. Así,
    en una pantalla chica la tabla se adapta al ancho disponible en vez de
    quedar más ancha que la ventana y cortarse."""
    for w in _descendientes(root):
        if w.winfo_class() != 'Treeview':
            continue
        for col in w['columns']:
            try:
                ancho = int(w.column(col, 'width'))
                w.column(col, width=max(45, int(ancho * factor)),
                         minwidth=45, stretch=True)
            except Exception:
                continue


_ajuste_instalado = False


def instalar_ajuste_dialogos() -> None:
    """Todos los diálogos (Toplevel de ttkbootstrap) quedan dentro de la
    pantalla (si el tamaño pedido es más grande que el monitor, se achica) y,
    en pantallas chicas, sus tablas se adaptan al ancho disponible."""
    global _ajuste_instalado
    if _ajuste_instalado:
        return
    _ajuste_instalado = True
    geometria_original = ttk.Toplevel.geometry
    init_original = ttk.Toplevel.__init__

    def geometry(self, new_geometry=None):
        if isinstance(new_geometry, str):
            m = re.fullmatch(r"(\d+)x(\d+)(.*)", new_geometry)
            if m:
                ancho = min(int(m.group(1)), self.winfo_screenwidth() - 30)
                alto = min(int(m.group(2)), self.winfo_screenheight() - 90)
                new_geometry = f"{ancho}x{alto}{m.group(3)}"
        return geometria_original(self, new_geometry)

    def init(self, *args, **kwargs):
        init_original(self, *args, **kwargs)
        self.after_idle(self._ajustar_para_pantalla_chica)

    def ajustar(self):
        try:
            if es_compacto(self):
                compactar_arboles(self)
        except Exception:
            pass

    ttk.Toplevel.geometry = geometry
    ttk.Toplevel.__init__ = init
    ttk.Toplevel._ajustar_para_pantalla_chica = ajustar


def partir_textos_largos(root, ancho: int) -> None:
    """Hace que los textos largos (avisos, ayudas, resúmenes) se partan en
    varios renglones en vez de ensanchar toda la pantalla. `ancho` es el
    ancho en píxeles a partir del cual se parten. Se aplica a todas las
    etiquetas (también a las que cambian de texto después): una etiqueta
    corta no se ve afectada."""
    for w in _descendientes(root):
        if w.winfo_class() != 'TLabel':
            continue
        try:
            if str(w.cget('wraplength')) in ('', '0'):
                w.configure(wraplength=ancho)
        except Exception:
            continue


def reducir_fuentes_grandes(root, factor: float = 0.82, desde: int = 24) -> None:
    """Achica un poco las letras muy grandes (títulos y totales de 24 puntos
    o más) en pantallas chicas, para que entren varios números en una fila.
    El resto de las letras no se toca."""
    import tkinter.font as tkfont
    for w in _descendientes(root):
        if w.winfo_class() != 'TLabel':
            continue
        try:
            f = tkfont.Font(root=w, font=w.cget('font'))
            tam = f.actual('size')
            if tam >= desde:
                nueva = tkfont.Font(root=w, family=f.actual('family'),
                                    size=max(14, int(tam * factor)),
                                    weight=f.actual('weight'))
                w.configure(font=nueva)
                w._fuente_reducida = nueva      # evita que se libere
        except Exception:
            continue


# ----- Hover y selección: que se note dónde está el mouse y qué se eligió ---

_COLOR_HOVER = '#e8f1fb'          # fila bajo el mouse
_COLOR_SELECCION = '#bcd9f5'      # fila elegida (clara, con letra oscura)
_COLOR_TEXTO_SELECCION = '#10243a'


def instalar_interaccion(root) -> None:
    """Mejora cómo responde la app al mouse:

    - Las filas de toda tabla se iluminan al pasar el mouse y la fila elegida
      queda en azul claro con letra oscura (antes un azul oscuro que tapaba
      los colores de la fila).
    - Los botones y las pestañas muestran la manita al pasar por encima.
    Se aplica a todo lo que se cree después, también diálogos."""
    style = ttk.Style()
    estilos_listos = set()

    def aplicar_colores(tree):
        """ttkbootstrap arma el estilo de cada tabla al crearla y pisa lo
        configurado antes: por eso se aplica cuando la tabla aparece."""
        nombre = str(tree.cget('style') or 'Treeview')
        if nombre in estilos_listos:
            return
        estilos_listos.add(nombre)
        style.map(nombre,
                  background=[('selected', _COLOR_SELECCION)],
                  foreground=[('selected', _COLOR_TEXTO_SELECCION)])

    ultimo = {}                       # árbol -> fila con el hover puesto

    def quitar_hover(tree):
        anterior = ultimo.pop(tree, None)
        if anterior and tree.exists(anterior):
            tags = tuple(t for t in tree.item(anterior, 'tags')
                         if t != 'hover')
            tree.item(anterior, tags=tags)

    def al_mover(event):
        tree = event.widget
        aplicar_colores(tree)
        try:
            fila = tree.identify_row(event.y)
        except Exception:
            return
        if fila == ultimo.get(tree):
            return
        quitar_hover(tree)
        if fila:
            tree.tag_configure('hover', background=_COLOR_HOVER)
            tree.item(fila, tags=tuple(tree.item(fila, 'tags')) + ('hover',))
            ultimo[tree] = fila

    root.bind_class('Treeview', '<Map>',
                    lambda e: aplicar_colores(e.widget), add='+')
    root.bind_class('Treeview', '<Motion>', al_mover, add='+')
    root.bind_class('Treeview', '<Leave>',
                    lambda e: quitar_hover(e.widget), add='+')
    for clase in ('TButton', 'Toolbutton', 'TCheckbutton', 'TRadiobutton',
                  'TCombobox'):
        root.bind_class(clase, '<Enter>',
                        lambda e: e.widget.configure(cursor='hand2'), add='+')
        root.bind_class(clase, '<Leave>',
                        lambda e: e.widget.configure(cursor=''), add='+')
