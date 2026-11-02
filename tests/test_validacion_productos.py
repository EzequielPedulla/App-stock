import pytest

from app.services.validacion_productos import validar_producto


def ok(barcode="0076625260587", name="Bidón Ártica", price="1500", stock="3",
       editando=False):
    return validar_producto(barcode, name, price, stock, editando)


def test_datos_validos_se_limpian():
    datos, errores = ok(name="  coca   cola  ", price="1.500,50", stock=" 12 ")
    assert errores == {}
    assert datos == {'barcode': '0076625260587', 'name': 'coca cola',
                     'price': 1500.5, 'stock': 12, 'unidad': 'u'}


def test_conserva_ceros_del_codigo():
    assert ok()[0]['barcode'] == "0076625260587"


def test_stock_vacio_es_cero():
    assert ok(stock="")[0]['stock'] == 0


@pytest.mark.parametrize("precio", ["", "abc", "0", "-5", "1e999", "nan",
                                    "99999999"])
def test_precio_invalido(precio):
    assert 'price' in ok(price=precio)[1]


def test_precio_con_punto_de_miles():
    assert ok(price="1.500")[0]['price'] == 1500.0
    assert ok(price="14.520")[0]['price'] == 14520.0


def test_precio_con_coma_o_punto():
    assert ok(price="1500,5")[0]['price'] == 1500.5
    assert ok(price="1500.5")[0]['price'] == 1500.5
    assert ok(price="$ 200")[0]['price'] == 200


@pytest.mark.parametrize("stock", ["1.5", "1,5", "abc", "--3", "99999999"])
def test_stock_invalido(stock):
    assert 'stock' in ok(stock=stock)[1]


def test_stock_negativo_solo_al_editar():
    assert 'stock' in ok(stock="-2")[1]
    assert ok(stock="-2", editando=True)[1] == {}


@pytest.mark.parametrize("codigo", ["", "  ", "12 34", "12/34", "x" * 21,
                                    "VAR-123456", "var1"])
def test_codigo_invalido(codigo):
    assert 'barcode' in ok(barcode=codigo)[1]


def test_nombre_vacio_o_largo():
    assert 'name' in ok(name="   ")[1]
    assert 'name' in ok(name="a" * 101)[1]


def test_varios_errores_a_la_vez():
    _, errores = validar_producto("", "", "", "x")
    assert set(errores) == {'barcode', 'name', 'price', 'stock'}


def test_producto_por_kilo_acepta_stock_decimal():
    datos, errores = validar_producto("111", "PAN", "4500", "12,5", unidad='kg')
    assert errores == {} and datos['unidad'] == 'kg' and datos['stock'] == 12.5


def test_producto_por_unidad_rechaza_stock_decimal():
    assert 'stock' in validar_producto("111", "PAN", "4500", "12,5")[1]
