"""Atajos de Ventas: un número corto vale como el código de barras."""

import pytest

from app.models import database as database_module
from app.models.database import Database
from app.models.product import Product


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


def _producto(db, codigo, nombre, unidad='u'):
    db.add_product(Product(codigo, nombre, 100.0, 5, unidad=unidad))
    return db.get_product_by_barcode(codigo).id


def test_el_numero_lleva_al_codigo_de_barras_del_producto(db):
    pan = _producto(db, '7790001112223', 'PAN', 'kg')
    db.set_atajos([('5', pan)])
    assert db.get_barcode_por_atajo('5') == '7790001112223'
    assert db.get_barcode_por_atajo('005') == '7790001112223'   # ceros de más
    assert db.get_barcode_por_atajo('6') is None
    assert db.get_barcode_por_atajo('7790001112223') is None    # no es atajo


def test_solo_valen_numeros_de_1_a_6_cifras(db):
    pan = _producto(db, 'P1', 'PAN')
    for malo in ('0', 'abc', '', '1234567', '-3', '4.5'):
        with pytest.raises(ValueError):
            db.set_atajos([(malo, pan)])
    assert db.get_atajos() == []


def test_no_se_repite_un_numero(db):
    a, b = _producto(db, 'P1', 'A'), _producto(db, 'P2', 'B')
    with pytest.raises(ValueError):
        db.set_atajos([('3', a), ('03', b)])


def test_el_numero_no_puede_ser_el_codigo_de_otro_producto(db):
    otro = _producto(db, '12', 'CODIGO CORTO')
    pan = _producto(db, 'P1', 'PAN')
    with pytest.raises(ValueError):
        db.set_atajos([('12', pan)])


def test_set_atajos_reemplaza_todo_y_se_lista_en_orden(db):
    a, b, c = (_producto(db, f'P{i}', f'N{i}') for i in range(3))
    db.set_atajos([('10', a), ('2', b), ('7', c)])
    assert [x['codigo'] for x in db.get_atajos()] == ['2', '7', '10']
    db.set_atajos([('1', c)])
    assert [(x['codigo'], x['name']) for x in db.get_atajos()] == [('1', 'N2')]


def test_un_producto_archivado_deja_de_responder_al_numero(db):
    pan = _producto(db, 'P1', 'PAN')
    db.set_atajos([('4', pan)])
    db.execute_query("SELECT 1")
    db.cursor.execute("UPDATE products SET archivado = 1 WHERE id = ?", (pan,))
    db.connection.commit()
    assert db.get_barcode_por_atajo('4') is None
    assert db.get_atajos() == []


def test_mas_vendidos_para_sugerir(db):
    a, b = _producto(db, 'P1', 'POCO'), _producto(db, 'P2', 'MUCHO')
    from datetime import datetime
    hoy = datetime.now().strftime('%Y-%m-%d 10:00:00')
    for pid, veces in ((a, 1), (b, 3)):
        for _ in range(veces):
            sid = db.add_sale(hoy, 100.0, 100.0, 0.0, 'efectivo')
            db.add_sale_detail(sid, pid, 1, 100.0)
    assert [p['name'] for p in db.get_mas_vendidos(5)] == ['MUCHO', 'POCO']
