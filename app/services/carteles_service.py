"""Genera el PDF de carteles de precio para pegar en los estantes.

Cada cartel lleva el nombre del producto y el precio bien grande, pensado
para que se lea de lejos. Se imprime en hoja A4 (cualquier impresora) con
varios carteles por hoja y líneas de corte."""

import math
import re
from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

# Colores de la app (los del ícono)
AZUL = colors.HexColor('#112f88')
NARANJA = colors.HexColor('#ff9f1c')
ROJO = colors.HexColor('#c0392b')
AMARILLO = colors.HexColor('#ffd60a')
GRIS_CORTE = colors.HexColor('#9aa5b1')

FUENTE = 'Helvetica-Bold'

# Estilos de color del cartel: (fondo del precio, número, símbolo $, marco)
ESTILOS = {
    'Azul': ('#112f88', '#ffffff', '#ffb627', '#112f88'),
    'Amarillo': ('#ffd60a', '#111111', '#111111', '#111111'),
    'Verde': ('#14783c', '#ffffff', '#ffe066', '#14783c'),
    'Negro': ('#1b1b1b', '#ffffff', '#ffd60a', '#1b1b1b'),
}
ESTILO_OFERTA = ('#c0392b', '#ffffff', '#ffd60a', '#c0392b')

# nombre -> (columnas, filas) en una hoja A4
TAMANOS = {
    'Grande (2 por hoja)': (1, 2),
    'Mediano (8 por hoja)': (2, 4),
    'Chico (24 por hoja)': (3, 8),
}
MARGEN_HOJA = 6 * mm
SEPARACION = 2.5 * mm


def formatear_precio(precio: float) -> str:
    """1600 -> '1.600'; 1600.5 -> '1.600,50' (formato argentino)."""
    precio = round(float(precio), 2)
    entero = int(precio)
    texto = f"{entero:,}".replace(',', '.')
    centavos = round((precio - entero) * 100)
    return texto if centavos == 0 else f"{texto},{centavos:02d}"


def nombre_para_cartel(nombre: str) -> str:
    """Pasa un nombre de inventario ('LASERENISIMA MULTI DEFENSAS 1L') a algo
    más legible para el cliente ('Laserenisima Multi Defensas 1L'): primera
    letra en mayúscula en cada palabra, y se dejan en mayúscula las que
    llevan números (1L, 500ML)."""
    def palabra(m):
        p = m.group(0)
        return p.upper() if any(c.isdigit() for c in p) else p.capitalize()
    return re.sub(r"[^\W_]+", palabra, nombre.strip())


def _limpio(texto: str) -> str:
    """El PDF usa la fuente estándar (Latin-1): cualquier símbolo raro se
    reemplaza para que no salga un cuadrado negro."""
    return texto.encode('cp1252', 'replace').decode('cp1252')


def _ajustar_texto(texto: str, ancho: float, alto: float, tam_max: float,
                   tam_min: float, max_lineas: int):
    """Busca el tamaño de letra más grande con el que el texto entra en el
    ancho y alto dados (en hasta `max_lineas` renglones). Devuelve
    (tamaño, renglones)."""
    tam = tam_max
    while tam >= tam_min:
        lineas = simpleSplit(texto, FUENTE, tam, ancho)
        if len(lineas) <= max_lineas and len(lineas) * tam * 1.12 <= alto:
            return tam, lineas
        tam -= 0.5
    return tam_min, simpleSplit(texto, FUENTE, tam_min, ancho)[:max_lineas]


TIPOS_PROMO = ['Normal', '2x1', '3x2', 'Descuento', 'Pack', 'Texto libre']


def _pct(p: float) -> str:
    return f"{p:g}".replace('.', ',')


def partes_cartel(item: dict) -> dict:
    """Descompone un cartel en lo que se dibuja: el nombre de arriba, una
    línea chica sobre el precio (`top`), lo grande del recuadro (`big`: el
    precio o un texto como "2x1"), una línea chica debajo (`bottom`), la
    leyenda del pie y si va como oferta (rojo). Lo usan el PDF y la vista
    previa para que se vean igual."""
    promo = item.get('promo') or {}
    tipo = promo.get('tipo', 'Normal')
    precio = float(item.get('precio') or 0)
    d = {'nombre': item.get('nombre', ''), 'top': None,
         'big': ('precio', precio), 'bottom': None, 'tachado': False,
         'oferta': bool(item.get('oferta')),
         # La franja amarilla "OFERTA" solo va en la oferta simple: las
         # promos (2x1, descuento...) ya se ven en el recuadro rojo y así el
         # nombre tiene más lugar.
         'franja': bool(item.get('oferta')),
         'leyenda': (item.get('leyenda') or '').strip()}
    if tipo in ('2x1', '3x2'):
        d.update(big=('texto', tipo), oferta=True, franja=False,
                 bottom=f"${formatear_precio(precio)} cada uno" if precio > 0
                 else None)
    elif tipo == 'Descuento':
        pct = float(promo.get('porcentaje') or 0)
        d.update(top=f"{_pct(pct)}% OFF",
                 big=('precio', round(precio * (1 - pct / 100))),
                 bottom=f"Antes ${formatear_precio(precio)}",
                 tachado=True, oferta=True, franja=False)
    elif tipo == 'Pack':
        n = max(1, int(promo.get('cantidad') or 2))
        total = float(promo.get('total') or 0)
        d.update(top=f"LLEVANDO {n}", big=('precio', total), oferta=True,
                 franja=False,
                 bottom=(f"${formatear_precio(total / n)} cada uno"
                         if total > 0 and n > 1 else None))
    elif tipo == 'Texto libre':
        d.update(nombre=promo.get('titulo', ''),
                 big=('texto', promo.get('texto', '')), oferta=False)
    return d


def _texto_linea(c, texto, x0, y0, ancho, alto, color, tam_max=None,
                 tachado=False):
    """Escribe `texto` centrado en una sola línea, con la letra más grande que
    entre en la caja (x0, y0, ancho, alto)."""
    texto = _limpio(texto)
    tam = tam_max or alto * 1.1
    while tam > 5 and stringWidth(texto, FUENTE, tam) > ancho:
        tam -= 0.5
    tam = min(tam, alto * 1.1)
    base = y0 + (alto - tam * 0.72) / 2
    c.setFillColor(color)
    c.setFont(FUENTE, tam)
    c.drawCentredString(x0 + ancho / 2, base, texto)
    if tachado:
        ancho_t = stringWidth(texto, FUENTE, tam)
        c.setStrokeColor(color)
        c.setLineWidth(max(1, tam * 0.07))
        c.line(x0 + (ancho - ancho_t) / 2, base + tam * 0.3,
               x0 + (ancho + ancho_t) / 2, base + tam * 0.3)
    return tam


def _dibujar_precio(c, valor, x0, y0, ancho, alto, num_color, signo_color):
    """Precio grande: el "$" va del mismo tamaño y en la misma línea."""
    texto = formatear_precio(valor)
    entero, _, centavos = texto.partition(',')
    gap = 0.05
    tam = alto * 1.12
    while True:
        ancho_total = (stringWidth('$', FUENTE, tam) + tam * gap
                       + stringWidth(entero, FUENTE, tam) + (
                           stringWidth(centavos, FUENTE, tam * 0.5)
                           if centavos else 0))
        if ancho_total <= ancho * 0.95 or tam <= 8:
            break
        tam -= 0.5
    x = x0 + (ancho - ancho_total) / 2
    base = y0 + (alto - tam * 0.72) / 2
    c.setFont(FUENTE, tam)
    c.setFillColor(colors.HexColor(signo_color))
    c.drawString(x, base, '$')
    x += stringWidth('$', FUENTE, tam) + tam * gap
    c.setFillColor(colors.HexColor(num_color))
    c.drawString(x, base, entero)
    if centavos:
        x += stringWidth(entero, FUENTE, tam)
        c.setFont(FUENTE, tam * 0.5)
        c.drawString(x, base + tam * 0.34, centavos)


def dibujar_cartel(c: canvas.Canvas, x: float, y: float, w: float, h: float,
                   item: dict, estilo: str = 'Azul') -> None:
    """Dibuja un cartel dentro del rectángulo (x, y, w, h). `item` tiene
    nombre, precio y, opcionalmente, oferta, promo y leyenda. Las ofertas y
    promociones siempre van en rojo, con su franja amarilla."""
    d = partes_cartel(item)
    oferta = d['oferta']
    pad = min(w, h) * 0.05
    fondo, num_color, signo_color, marco = (
        ESTILO_OFERTA if oferta else ESTILOS.get(estilo, ESTILOS['Azul']))

    # Marco
    c.setStrokeColor(colors.HexColor(marco))
    c.setLineWidth(max(1.2, h * 0.012))
    c.setFillColor(colors.white)
    c.roundRect(x, y, w, h, radius=min(w, h) * 0.06, stroke=1, fill=1)

    # Leyenda del pie (ej. "Válido hasta el domingo")
    ley_h = h * 0.10 if d['leyenda'] else 0
    if ley_h:
        _texto_linea(c, d['leyenda'], x + pad, y + pad * 0.8, w - 2 * pad,
                     ley_h, colors.HexColor('#333333'), tam_max=ley_h * 0.9)

    top = y + h - pad
    # Franja de oferta (arriba)
    if d['franja']:
        franja_h = h * 0.13
        c.setFillColor(AMARILLO)
        c.setStrokeColor(AMARILLO)
        c.roundRect(x + pad, top - franja_h, w - 2 * pad, franja_h,
                    radius=franja_h * 0.3, stroke=0, fill=1)
        c.setFillColor(ROJO)
        tam = franja_h * 0.62
        c.setFont(FUENTE, tam)
        c.drawCentredString(x + w / 2, top - franja_h + (franja_h - tam * 0.72) / 2,
                            'OFERTA')
        top -= franja_h + pad * 0.5

    # Bloque grande (abajo): ocupa más de la mitad del cartel
    bloque_h = h * (0.60 if (d['top'] or d['bottom']) else 0.56)
    if ley_h:
        bloque_h -= h * 0.04      # deja lugar al nombre
    bloque_y = y + pad + ley_h + (pad * 0.5 if ley_h else 0)
    bloque_w = w - 2 * pad
    c.setFillColor(colors.HexColor(fondo))
    c.roundRect(x + pad, bloque_y, bloque_w, bloque_h,
                radius=min(w, h) * 0.04, stroke=0, fill=1)

    alto_top = bloque_h * 0.24 if d['top'] else 0
    alto_bot = bloque_h * 0.22 if d['bottom'] else 0
    inner_x = x + pad + bloque_w * 0.03
    inner_w = bloque_w * 0.94
    if d['top']:
        _texto_linea(c, d['top'], inner_x, bloque_y + bloque_h - alto_top,
                     inner_w, alto_top * 0.92, colors.HexColor(signo_color))
    if d['bottom']:
        _texto_linea(c, d['bottom'], inner_x, bloque_y + alto_bot * 0.08,
                     inner_w, alto_bot * 0.9, colors.HexColor(num_color),
                     tachado=d['tachado'])
    main_y = bloque_y + alto_bot
    main_h = bloque_h - alto_top - alto_bot
    if d['top'] or d['bottom']:
        # un poco de aire entre lo grande y las líneas chicas
        main_y += main_h * 0.06
        main_h *= 0.88
    tipo, valor = d['big']
    if tipo == 'precio':
        _dibujar_precio(c, valor, x + pad, main_y, bloque_w, main_h,
                        num_color, signo_color)
    else:
        texto = _limpio(valor)
        # Una línea si queda bien grande; si no, hasta dos renglones
        tam1 = main_h * 1.1
        while tam1 > 5 and stringWidth(texto, FUENTE, tam1) > inner_w:
            tam1 -= 0.5
        if tam1 >= main_h * 0.55 or ' ' not in texto:
            _texto_linea(c, texto, inner_x, main_y, inner_w, main_h,
                         colors.HexColor(num_color))
        else:
            tam2, lineas = _ajustar_texto(
                texto, inner_w, main_h * 0.95, tam_max=main_h * 0.6,
                tam_min=6, max_lineas=2)
            c.setFillColor(colors.HexColor(num_color))
            c.setFont(FUENTE, tam2)
            yy = main_y + (main_h + len(lineas) * tam2 * 1.12) / 2
            for linea in lineas:
                yy -= tam2 * 1.12
                c.drawCentredString(x + w / 2, yy + tam2 * 0.18, linea)

    # Nombre (entre el borde de arriba y el bloque)
    if d['nombre'].strip():
        base_nombre = bloque_y + bloque_h + pad * 0.8
        nombre_h = top - base_nombre
        c.setFillColor(colors.HexColor('#111111'))
        tam_n, lineas = _ajustar_texto(
            _limpio(d['nombre']), w - 4 * pad, max(nombre_h, 1),
            tam_max=max(nombre_h, 1) * 0.62, tam_min=5,
            max_lineas=3 if h > 100 * mm else 2)
        alto_texto = len(lineas) * tam_n * 1.12
        y_linea = base_nombre + (nombre_h + alto_texto) / 2
        c.setFont(FUENTE, tam_n)
        for linea in lineas:
            y_linea -= tam_n * 1.12
            c.drawCentredString(x + w / 2, y_linea + tam_n * 0.18, linea)


def carteles_por_hoja(tamano: str) -> int:
    cols, filas = TAMANOS[tamano]
    return cols * filas


def generar_pdf(items: list, tamano: str, ruta, estilo: str = 'Azul') -> str:
    """Arma el PDF. `items` es una lista de dicts con nombre, precio, copias
    y, opcionalmente, oferta, promo (tipo 2x1, 3x2, Descuento, Pack o Texto
    libre) y leyenda. Devuelve la ruta del archivo generado."""
    cols, filas = TAMANOS[tamano]
    ancho_pag, alto_pag = A4
    celda_w = (ancho_pag - 2 * MARGEN_HOJA) / cols
    celda_h = (alto_pag - 2 * MARGEN_HOJA) / filas

    carteles = []
    for it in items:
        carteles += [it] * max(1, int(it.get('copias', 1)))

    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(ruta), pagesize=A4)
    c.setTitle('Carteles de precio')
    por_hoja = cols * filas
    for i, it in enumerate(carteles):
        pos = i % por_hoja
        if i and pos == 0:
            c.showPage()
        col, fila = pos % cols, pos // cols
        cx = MARGEN_HOJA + col * celda_w
        cy = alto_pag - MARGEN_HOJA - (fila + 1) * celda_h
        # Línea de corte (punteada, gris claro) alrededor de la celda
        c.setStrokeColor(GRIS_CORTE)
        c.setLineWidth(0.4)
        c.setDash(2, 3)
        c.rect(cx, cy, celda_w, celda_h, stroke=1, fill=0)
        c.setDash()
        dibujar_cartel(
            c, cx + SEPARACION, cy + SEPARACION,
            celda_w - 2 * SEPARACION, celda_h - 2 * SEPARACION, it, estilo)
    c.showPage()
    c.save()
    return str(ruta)


def ruta_nueva(carpeta) -> Path:
    return Path(carpeta) / f"carteles_{datetime.now():%Y%m%d_%H%M%S}.pdf"


def hojas_necesarias(items: list, tamano: str) -> int:
    total = sum(max(1, int(i.get('copias', 1))) for i in items)
    return math.ceil(total / carteles_por_hoja(tamano)) if total else 0
