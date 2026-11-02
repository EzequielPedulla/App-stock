"""Estadística de un grupo de productos (ej. pan): por día, semana y día de
la semana, contando solo los días con el local abierto."""
import pytest

from app.models import database as database_module
from app.models.database import Database
from app.services.estadisticas import calcular, variacion


def test_dias_del_rango_con_ceros_y_abiertos():
    # 2026-10-12 es lunes
    filas = [{'dia': '2026-10-12', 'cantidad': 10, 'monto': 1000},
             {'dia': '2026-10-14', 'cantidad': 4, 'monto': 400}]
    r = calcular(filas, ['2026-10-12', '2026-10-13', '2026-10-14'],
                 '2026-10-12', '2026-10-18')
    assert len(r['dias']) == 7
    assert [d['abierto'] for d in r['dias']] == [True, True, True] + [False] * 4
    assert r['totales']['cantidad'] == 14
    assert r['totales']['dias_abiertos'] == 3
    assert r['totales']['promedio'] == pytest.approx(14 / 3)   # el martes (0) cuenta
    assert r['totales']['mejor']['fecha'] == '2026-10-12'
    assert r['totales']['peor']['fecha'] == '2026-10-13'


def test_dia_cerrado_no_baja_el_promedio():
    filas = [{'dia': '2026-10-12', 'cantidad': 10, 'monto': 0}]
    r = calcular(filas, ['2026-10-12'], '2026-10-12', '2026-10-18')
    assert r['totales']['promedio'] == 10        # un solo día abierto


def test_promedio_por_dia_de_la_semana_y_marcas():
    # dos lunes (10 y 20) y dos sábados (4 y 6)
    filas = [{'dia': '2026-10-05', 'cantidad': 10, 'monto': 0},
             {'dia': '2026-10-10', 'cantidad': 4, 'monto': 0},
             {'dia': '2026-10-12', 'cantidad': 20, 'monto': 0},
             {'dia': '2026-10-17', 'cantidad': 6, 'monto': 0}]
    r = calcular(filas, [f['dia'] for f in filas], '2026-10-05', '2026-10-18')
    lunes, sabado = r['semana_dia'][0], r['semana_dia'][5]
    assert lunes['promedio'] == 15 and lunes['dias'] == 2
    assert sabado['promedio'] == 5
    assert lunes['marca'] == 'mejor' and sabado['marca'] == 'peor'
    assert (lunes['mejor'], lunes['peor']) == (20, 10)


def test_semanas_con_variacion_solo_si_estan_completas():
    filas = [{'dia': '2026-10-05', 'cantidad': 10, 'monto': 0},
             {'dia': '2026-10-12', 'cantidad': 15, 'monto': 0}]
    r = calcular(filas, [f['dia'] for f in filas], '2026-10-05', '2026-10-18')
    a, b = r['semanas']
    assert a['cantidad'] == 10 and b['cantidad'] == 15
    assert a['variacion'] is None and b['variacion'] == pytest.approx(50)
    # rango que corta una semana: no se compara
    r = calcular(filas, [f['dia'] for f in filas], '2026-10-07', '2026-10-18')
    assert r['semanas'][1]['variacion'] is None


def test_sin_ventas():
    r = calcular([], [], '2026-10-01', '2026-10-07')
    assert r['totales']['cantidad'] == 0 and r['totales']['mejor'] is None
    assert all(s['marca'] is None for s in r['semana_dia'])


def test_variacion():
    assert variacion(15, 10) == 50 and variacion(5, 0) is None


# ----- base de datos -----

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


def _producto(db, codigo, nombre, precio, unidad='u'):
    db.cursor.execute(
        "INSERT INTO products (barcode, name, price, stock, unidad) "
        "VALUES (?, ?, ?, 0, ?)", (codigo, nombre, precio, unidad))
    db.connection.commit()
    return db.get_product_by_barcode(codigo).id


def _venta(db, fecha, items, estado='active'):
    sid = db.add_sale(fecha, sum(q * p for _, q, p in items), 0, 0, 'efectivo')
    for pid, q, p in items:
        db.add_sale_detail(sid, pid, q, p)
    if estado != 'active':
        db.cursor.execute("UPDATE sales SET status=? WHERE id=?", (estado, sid))
        db.connection.commit()
    return sid


def test_grupos_y_ventas_del_grupo(db):
    pan = _producto(db, 'P1', 'PAN FRANCES', 4500, 'kg')
    fac = _producto(db, 'F1', 'FACTURA', 500)
    gal = _producto(db, 'G1', 'GALLETITAS', 1800)
    gid = db.add_grupo('  Pan  ')
    db.set_productos_grupo(gid, [pan, pan])
    assert [g['nombre'] for g in db.get_grupos()] == ['Pan']
    assert db.get_grupos()[0]['productos'] == 1
    _venta(db, '2026-10-12 09:00:00', [(pan, 0.5, 4500), (gal, 2, 1800)])
    _venta(db, '2026-10-12 18:00:00', [(pan, 0.25, 4500)])
    _venta(db, '2026-10-13 10:00:00', [(gal, 1, 1800)])          # no hay pan
    _venta(db, '2026-10-14 10:00:00', [(pan, 3, 4500)], estado='cancelled')
    filas, abiertos, unidad = db.get_ventas_grupo(gid, '2026-10-12', '2026-10-18')
    assert unidad == 'kg'
    assert len(filas) == 1 and filas[0]['dia'] == '2026-10-12'
    assert filas[0]['cantidad'] == pytest.approx(0.75)
    assert filas[0]['monto'] == pytest.approx(3375)
    assert abiertos == ['2026-10-12', '2026-10-13']              # la anulada no cuenta
    r = calcular(filas, abiertos, '2026-10-12', '2026-10-18')
    assert r['totales']['promedio'] == pytest.approx(0.375)       # 0,75 kg en 2 días abiertos
    db.set_productos_grupo(gid, [pan, fac])
    assert db.get_ventas_grupo(gid, '2026-10-12', '2026-10-18')[2] == 'mixto'


def test_grupo_nombre_repetido_o_vacio(db):
    db.add_grupo('Pan')
    with pytest.raises(Exception):
        db.add_grupo('Pan')
    with pytest.raises(ValueError):
        db.add_grupo('   ')


def test_borrar_grupo(db):
    pid = _producto(db, 'P1', 'PAN', 100)
    gid = db.add_grupo('Pan')
    db.set_productos_grupo(gid, [pid])
    db.delete_grupo(gid)
    assert db.get_grupos() == []
    assert db.get_product_by_barcode('P1') is not None


def test_buscador_varias_palabras_sin_tildes(db):
    _producto(db, 'A1', 'PAN DULCE VALENCIANO', 2450)
    _producto(db, 'A2', 'PAN LACTAL BLANCO', 2100)
    _producto(db, 'A3', 'DULCE DE LECHE', 1500)
    _producto(db, 'VAR-1', 'PAN VARIOS', 100)
    nombres = lambda t: [p['name'] for p in db.buscar_productos(t)]
    assert nombres('pan dulce') == ['PAN DULCE VALENCIANO']
    assert nombres('dulce pan') == ['PAN DULCE VALENCIANO']        # cualquier orden
    assert set(nombres('pan')) == {'PAN DULCE VALENCIANO', 'PAN LACTAL BLANCO'}  # sin VAR
    assert nombres('a2') == ['PAN LACTAL BLANCO']                    # por código
    assert len(nombres('   ')) == 3                     # sin texto: todos (sin VAR)
    # primero los que empiezan con lo escrito
    assert nombres('dulce')[0] == 'DULCE DE LECHE'


def test_ventas_de_un_producto_suelto_y_desglose(db):
    pan = _producto(db, 'P1', 'PAN FRANCES', 4500, 'kg')
    sal = _producto(db, 'P2', 'PAN SALVADO', 5200, 'kg')
    _venta(db, '2026-10-12 09:00:00', [(pan, 1.5, 4500), (sal, 0.5, 5200)])
    _venta(db, '2026-10-13 09:00:00', [(pan, 0.5, 4500)])
    filas, abiertos, unidad, desglose = db.get_ventas_productos(
        [pan], '2026-10-12', '2026-10-18')
    assert unidad == 'kg' and [f['dia'] for f in filas] == ['2026-10-12', '2026-10-13']
    assert [d['nombre'] for d in desglose] == ['PAN FRANCES']
    assert desglose[0]['cantidad'] == pytest.approx(2.0)
    _, _, _, desglose = db.get_ventas_productos([pan, sal], '2026-10-12', '2026-10-18')
    assert [d['nombre'] for d in desglose] == ['PAN FRANCES', 'PAN SALVADO']   # el que más vendió primero
    assert db.get_ventas_productos([], '2026-10-12', '2026-10-18') == ([], [], 'u', [])
