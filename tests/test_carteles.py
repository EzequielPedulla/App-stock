"""Tests de los carteles de precio (PDF para los estantes)."""

import re

import pytest

from app.models import database as database_module
from app.models.database import Database
from app.models.product import Product
from app.services import carteles_service as cs


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(database_module, 'DB_PATH', tmp_path / 'test.db')
    anterior = (Database._instance, Database._connection)
    Database._instance = None
    Database._connection = None
    base = Database()
    yield base
    base.connection.close()
    Database._instance, Database._connection = anterior


def _paginas(ruta) -> int:
    datos = open(ruta, 'rb').read()
    assert datos.startswith(b'%PDF')
    return len(re.findall(rb'/Type\s*/Page[^s]', datos))


def test_formato_de_precio_argentino():
    assert cs.formatear_precio(1600) == '1.600'
    assert cs.formatear_precio(300) == '300'
    assert cs.formatear_precio(12500) == '12.500'
    assert cs.formatear_precio(3537.5) == '3.537,50'
    assert cs.formatear_precio(1234567) == '1.234.567'
    assert cs.formatear_precio(99.99) == '99,99'


def test_nombre_para_cartel_es_legible_y_respeta_medidas():
    f = cs.nombre_para_cartel
    assert f('LECHE LA SERENISIMA C/VITAMINA') == 'Leche La Serenisima C/Vitamina'
    assert f('  BRAHMA 710 ') == 'Brahma 710'
    assert f('ACEITE PRADOS DEL SOL 900ML') == 'Aceite Prados Del Sol 900ML'
    assert f('galletitas oreo 118g') == 'Galletitas Oreo 118G'
    assert f('JOSÉ ÁNGEL') == 'José Ángel'


def test_el_texto_largo_se_achica_hasta_entrar():
    nombre = 'Alfajor Havanna Chocolate Negro con Dulce de Leche Edicion Especial'
    tam, lineas = cs._ajustar_texto(nombre, 150, 40, tam_max=30, tam_min=6,
                                    max_lineas=3)
    assert 6 <= tam < 30 and 1 <= len(lineas) <= 3
    from reportlab.pdfbase.pdfmetrics import stringWidth
    assert all(stringWidth(l, cs.FUENTE, tam) <= 150.5 for l in lineas)
    # un nombre corto usa la letra más grande
    tam2, _ = cs._ajustar_texto('Pan', 150, 40, tam_max=30, tam_min=6,
                                max_lineas=3)
    assert tam2 == 30


@pytest.mark.parametrize('tamano,por_hoja', [
    ('Grande (2 por hoja)', 2), ('Mediano (8 por hoja)', 8),
    ('Chico (24 por hoja)', 24)])
def test_el_pdf_tiene_las_hojas_correctas(tmp_path, tamano, por_hoja):
    items = [{'nombre': f'Producto {i}', 'precio': 100 + i, 'copias': 1}
             for i in range(por_hoja + 1)]            # una más que una hoja
    assert cs.carteles_por_hoja(tamano) == por_hoja
    assert cs.hojas_necesarias(items, tamano) == 2
    ruta = cs.generar_pdf(items, tamano, tmp_path / 'c.pdf')
    assert _paginas(ruta) == 2


def test_las_copias_se_multiplican(tmp_path):
    items = [{'nombre': 'Leche', 'precio': 1600, 'copias': 3},
             {'nombre': 'Pan', 'precio': 300, 'copias': 6, 'oferta': True}]
    assert cs.hojas_necesarias(items, 'Mediano (8 por hoja)') == 2   # 9 carteles
    assert _paginas(cs.generar_pdf(items, 'Mediano (8 por hoja)',
                                   tmp_path / 'c.pdf')) == 2


def test_casos_raros_no_rompen_el_pdf(tmp_path):
    items = [
        {'nombre': 'Ñandú 🍫 Café "Especial" — 100% <b>', 'precio': 0.5, 'copias': 1},
        {'nombre': 'x' * 300, 'precio': 99999999, 'copias': 1, 'oferta': True},
        {'nombre': '', 'precio': 1, 'copias': 1},
    ]
    for tam in cs.TAMANOS:
        assert _paginas(cs.generar_pdf(items, tam, tmp_path / 'raro.pdf')) >= 1


def test_nombres_para_cartel_se_guardan_y_se_pueden_borrar(db):
    db.add_product(Product('111', 'LECHE X', 1600.0))
    pid = db.get_product_by_barcode('111').id
    assert db.get_nombres_cartel() == {}
    db.set_nombre_cartel(pid, 'Leche La Serenísima 1L')
    assert db.get_nombres_cartel() == {pid: 'Leche La Serenísima 1L'}
    db.set_nombre_cartel(pid, 'Leche entera 1L')            # cambia, no duplica
    assert db.get_nombres_cartel() == {pid: 'Leche entera 1L'}
    db.set_nombre_cartel(pid, '   ')                          # vacío = borrar
    assert db.get_nombres_cartel() == {}


def test_buscar_productos_ignora_tildes_mayusculas_y_varios(db):
    db.add_product(Product('7790001', 'LECHE LA SERENÍSIMA 1L', 1600.0))
    db.add_product(Product('7790002', 'Coca Cola 500ml', 1250.0))
    db.add_product(Product('VAR-123456', 'VARIOS', 500.0))
    nombres = lambda t: [p['name'] for p in db.buscar_productos(t)]
    assert nombres('serenisima') == ['LECHE LA SERENÍSIMA 1L']
    assert nombres('COCA') == ['Coca Cola 500ml']
    assert nombres('779000') == ['Coca Cola 500ml', 'LECHE LA SERENÍSIMA 1L']
    assert nombres('varios') == []                    # no incluye "Varios"
    assert len(nombres('')) == 2


@pytest.mark.parametrize('estilo', list(cs.ESTILOS))
def test_todos_los_estilos_generan_pdf(tmp_path, estilo):
    items = [{'nombre': 'Leche', 'precio': 1600, 'copias': 1},
             {'nombre': 'Pan', 'precio': 300.5, 'copias': 1, 'oferta': True}]
    ruta = cs.generar_pdf(items, 'Mediano (8 por hoja)', tmp_path / 'e.pdf',
                          estilo)
    assert _paginas(ruta) == 1


def test_estilo_desconocido_usa_el_azul(tmp_path):
    ruta = cs.generar_pdf([{'nombre': 'Leche', 'precio': 1, 'copias': 1}],
                          'Chico (24 por hoja)', tmp_path / 'e.pdf', 'Fucsia')
    assert _paginas(ruta) == 1


# ===== Promociones y carteles de texto libre =====

def test_partes_de_un_cartel_normal_y_de_oferta():
    d = cs.partes_cartel({'nombre': 'Leche', 'precio': 1600})
    assert d['big'] == ('precio', 1600.0) and d['top'] is None
    assert d['oferta'] is False and d['franja'] is False
    d = cs.partes_cartel({'nombre': 'Pan', 'precio': 300, 'oferta': True})
    assert d['oferta'] is True and d['franja'] is True


def test_partes_2x1_y_3x2_muestran_el_precio_por_unidad():
    d = cs.partes_cartel({'nombre': 'Oreo', 'precio': 1890,
                          'promo': {'tipo': '2x1'}})
    assert d['big'] == ('texto', '2x1') and d['oferta'] and not d['franja']
    assert d['bottom'] == '$1.890 cada uno'
    d = cs.partes_cartel({'nombre': 'X', 'precio': 800,
                          'promo': {'tipo': '3x2'}})
    assert d['big'] == ('texto', '3x2')
    # sin precio no hay línea de "cada uno"
    assert cs.partes_cartel({'nombre': 'X', 'precio': 0,
                             'promo': {'tipo': '2x1'}})['bottom'] is None


def test_partes_descuento_calcula_el_precio_nuevo():
    d = cs.partes_cartel({'nombre': 'Coca', 'precio': 3200,
                          'promo': {'tipo': 'Descuento', 'porcentaje': 20}})
    assert d['top'] == '20% OFF'
    assert d['big'] == ('precio', 2560)
    assert d['bottom'] == 'Antes $3.200' and d['tachado'] is True
    d = cs.partes_cartel({'nombre': 'X', 'precio': 1000,
                          'promo': {'tipo': 'Descuento', 'porcentaje': 12.5}})
    assert d['top'] == '12,5% OFF' and d['big'] == ('precio', 875)


def test_partes_pack_y_texto_libre():
    d = cs.partes_cartel({'nombre': 'Brahma', 'precio': 2430,
                          'promo': {'tipo': 'Pack', 'cantidad': 6,
                                    'total': 13500}})
    assert d['top'] == 'LLEVANDO 6' and d['big'] == ('precio', 13500.0)
    assert d['bottom'] == '$2.250 cada uno'
    d = cs.partes_cartel({'nombre': 'ignorado', 'precio': 0,
                          'promo': {'tipo': 'Texto libre', 'titulo': 'Semana',
                                    'texto': 'OFERTAS'}, 'leyenda': ' hasta el 20 '})
    assert d['nombre'] == 'Semana' and d['big'] == ('texto', 'OFERTAS')
    assert d['oferta'] is False and d['leyenda'] == 'hasta el 20'


@pytest.mark.parametrize('tamano', list(cs.TAMANOS))
@pytest.mark.parametrize('estilo', ['Amarillo', 'Azul'])
def test_el_pdf_con_todas_las_promos_y_leyendas_se_genera(tmp_path, tamano,
                                                           estilo):
    items = [
        {'nombre': 'Galletitas Oreo 118g', 'precio': 1890, 'copias': 2,
         'promo': {'tipo': '2x1'}, 'leyenda': 'Válido hasta el domingo'},
        {'nombre': 'Coca Cola 2.25L', 'precio': 3200, 'copias': 1,
         'promo': {'tipo': 'Descuento', 'porcentaje': 20}},
        {'nombre': 'Cerveza Brahma', 'precio': 2430, 'copias': 1,
         'promo': {'tipo': 'Pack', 'cantidad': 6, 'total': 13500}},
        {'nombre': 'x', 'precio': 0, 'copias': 1,
         'promo': {'tipo': 'Texto libre', 'titulo': '',
                   'texto': 'Pan caliente a las 18 hs todos los días'}},
        {'nombre': 'Texto ñandú 🍫', 'precio': 1, 'copias': 1,
         'promo': {'tipo': 'Texto libre', 'titulo': 'T' * 200, 'texto': ''},
         'leyenda': 'L' * 200},
    ]
    ruta = cs.generar_pdf(items, tamano, tmp_path / 'p.pdf', estilo)
    assert _paginas(ruta) == cs.hojas_necesarias(items, tamano)
