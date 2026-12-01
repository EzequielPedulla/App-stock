"""Indicadores para decidir (Reportes → detalle del período)."""

import pytest

from app.models import database as database_module
from app.models.database import Database
from app.models.product import Product
from app.services import indicadores as ind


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


def _venta(db, fecha_hora, total, metodo='efectivo', detalles=()):
    sid = db.add_sale(fecha_hora, total, total, 0.0, metodo)
    for product_id, cant, precio in detalles:
        db.add_sale_detail(sid, product_id, cant, precio)
    return sid


def test_variacion_porcentual():
    assert ind.variacion(120, 100) == pytest.approx(20)
    assert ind.variacion(80, 100) == pytest.approx(-20)
    assert ind.variacion(50, 0) is None          # sin período anterior


def test_indicadores_de_un_periodo_con_comparacion(db):
    # Período anterior (3 días): 3.000 vendidos. Actual (3 días): 6.000.
    for dia in ('2026-09-27', '2026-09-28', '2026-09-29'):
        _venta(db, f'{dia} 10:00:00', 1000.0)
    for dia, monto in (('2026-09-30', 1000.0), ('2026-10-01', 2000.0),
                       ('2026-10-02', 3000.0)):
        _venta(db, f'{dia} 10:00:00', monto)
    _venta(db, '2026-10-02 11:00:00', 1000.0, 'fiado')    # fiada: no es cobrada
    db.create_caja_sesion('2026-10-01', 0.0)
    ses = db.get_caja_sesion_by_fecha('2026-10-01')
    db.add_caja_movimiento(ses['id'], 'gasto', 'Luz', 1500.0, 'efectivo')
    db.add_caja_movimiento(ses['id'], 'retiro', 'Retiro', 1000.0, 'efectivo')

    a = db.get_analisis_periodo('2026-09-30', '2026-10-02')
    k = ind.calcular_indicadores(a)
    # vendido cobrado 6.000; ventas totales (con la fiada) 7.000 en 3 días
    assert k['ventas_por_dia'][0] == pytest.approx(7000 / 3)
    assert k['ventas_por_dia'][1] == pytest.approx(
        (7000 / 3 - 1000) / 1000 * 100)           # contra 1.000 por día
    assert k['cant_por_dia'][0] == pytest.approx(4 / 3)
    assert k['ticket'][0] == pytest.approx(7000 / 4)
    # queda 4.500 de 6.000 vendidos = 75 de cada 100
    assert k['margen'][0] == pytest.approx(75.0)
    assert k['gastos_pct'][0] == pytest.approx(25.0)
    assert k['retiros_vs_resultado'][0] == pytest.approx(1000 / 4500 * 100)
    assert k['fiado_pct'][0] == pytest.approx(1000 / 7000 * 100)
    assert k['mix'][0]['fiado'] == pytest.approx(1000 / 7000 * 100)
    assert sum(k['mix'][0].values()) == pytest.approx(100.0)


def test_indicadores_sin_ventas_no_dividen_por_cero(db):
    k = ind.calcular_indicadores(db.get_analisis_periodo('2026-10-01', '2026-10-03'))
    assert k['margen'][0] is None and k['gastos_pct'][0] is None
    assert k['ticket'][0] == 0 and k['ventas_por_dia'][0] == 0
    assert k['retiros_vs_resultado'][0] is None
    assert k['fiado_pct'][0] is None


def test_dias_de_la_semana_marca_mejor_y_peor(db):
    # 2 lunes (más fuertes) y 2 domingos (más flojos) en 14 días
    for dia, monto in (('2026-09-21', 5000), ('2026-09-28', 5000),   # lunes
                       ('2026-09-27', 1000), ('2026-10-04', 1000),   # domingos
                       ('2026-09-23', 2000), ('2026-09-30', 2000)):  # miércoles
        _venta(db, f'{dia} 10:00:00', float(monto))
    a = db.get_analisis_periodo('2026-09-21', '2026-10-04')
    filas = ind.dias_de_la_semana(a)
    assert [f['dia'] for f in filas][:2] == ['Lunes', 'Martes']
    por_dia = {f['dia']: f for f in filas}
    assert por_dia['Lunes']['marca'] == 'mejor'
    assert por_dia['Domingo']['marca'] is None or por_dia['Domingo']['marca'] == 'peor'
    peor = [f for f in filas if f['marca'] == 'peor'][0]
    assert peor['por_hora'] <= min(
        f['por_hora'] for f in filas if f['dias'] >= 2 and f['horas'])
    assert por_dia['Lunes']['promedio'] == pytest.approx(5000)
    assert por_dia['Lunes']['vs_promedio'] > 0


def test_horas_fuertes_ordenadas_por_lo_vendido(db):
    _venta(db, '2026-10-01 10:15:00', 1000.0)
    _venta(db, '2026-10-01 10:45:00', 1000.0)
    _venta(db, '2026-10-01 18:05:00', 5000.0)
    _venta(db, '2026-10-02 18:30:00', 3000.0)
    _venta(db, '2026-10-02 13:00:00', 500.0)
    horas = ind.horas_fuertes(db.get_analisis_periodo('2026-10-01', '2026-10-02'))
    assert horas[0]['franja'] == '18:00 a 19:00' and horas[0]['total'] == 8000.0
    assert horas[0]['ventas'] == 2
    assert horas[1]['franja'] == '10:00 a 11:00'
    assert sum(h['pct'] for h in horas) == pytest.approx(100.0)


def test_top_productos_no_cuenta_varios_y_calcula_su_peso(db):
    db.add_product(Product('1', 'COCA', 1000.0))
    db.add_product(Product('2', 'PAN', 300.0))
    db.add_product(Product('VAR-1', 'VARIOS', 500.0))
    coca = db.get_product_by_barcode('1').id
    pan = db.get_product_by_barcode('2').id
    varios = db.get_product_by_barcode('VAR-1').id
    _venta(db, '2026-10-01 10:00:00', 4300.0,
           detalles=[(coca, 3, 1000.0), (pan, 5, 300.0)])
    _venta(db, '2026-10-01 11:00:00', 1000.0, detalles=[(varios, 2, 500.0)])
    r = db.get_resumen_periodo('2026-10-01', '2026-10-01')
    top = ind.top_productos(r)
    assert [(f['producto'], f['unidades']) for f in top['filas']] == [
        ('PAN', 5), ('COCA', 3)]                  # por unidades
    assert top['filas'][0]['puesto'] == 1
    assert top['varios'] == 1000.0
    assert top['varios_pct'] == pytest.approx(1000 / 5500 * 100)
    assert top['filas'][1]['pct'] == pytest.approx(3000 / 5500 * 100)


def test_el_top_llega_hasta_100_productos(db):
    """La base trae hasta 100 productos (la pantalla muestra los que se
    elijan, 20 por defecto) y siempre el de más unidades primero."""
    detalles = []
    for i in range(120):
        db.add_product(Product(f'P{i}', f'PRODUCTO {i}', 100.0))
        detalles.append((db.get_product_by_barcode(f'P{i}').id, i + 1, 100.0))
    _venta(db, '2026-10-01 10:00:00', 1.0, detalles=detalles)
    r = db.get_resumen_periodo('2026-10-01', '2026-10-01')
    top = ind.top_productos(r)
    assert len(top['filas']) == 100
    assert top['filas'][0]['producto'] == 'PRODUCTO 119'   # el de más unidades


# ===== Horarios distintos (ej. un día que abre menos horas) =====

def test_un_dia_que_abre_menos_horas_no_es_el_mas_flojo_por_hora(db):
    # Lunes: 10 a 18 hs (9 horas) vendiendo 900 por día = 100 por hora.
    # Domingo: solo de 8 a 12 (5 horas) vendiendo 600 por día = 120 por hora.
    for dia in ('2026-09-21', '2026-09-28'):                 # lunes
        for h in range(10, 19):
            _venta(db, f'{dia} {h:02d}:30:00', 100.0)
    for dia in ('2026-09-27', '2026-10-04'):                 # domingos
        for h in range(8, 13):
            _venta(db, f'{dia} {h:02d}:30:00', 120.0)
    a = db.get_analisis_periodo('2026-09-21', '2026-10-04')
    filas = {f['dia']: f for f in ind.dias_de_la_semana(a)}
    assert filas['Domingo']['promedio'] < filas['Lunes']['promedio']   # vende menos por día
    assert filas['Domingo']['horas'] == 5 and filas['Lunes']['horas'] == 9
    assert filas['Domingo']['por_hora'] == pytest.approx(120.0)
    assert filas['Lunes']['por_hora'] == pytest.approx(100.0)
    assert filas['Domingo']['marca'] == 'mejor'                         # mejor por hora
    assert filas['Lunes']['marca'] == 'peor'


def test_las_horas_flojas_solo_miran_las_horas_con_el_local_abierto(db):
    # Los domingos cierran a las 12: no tienen que figurar como "tarde floja".
    for dia in ('2026-09-27', '2026-10-04'):
        for h in range(8, 13):
            _venta(db, f'{dia} {h:02d}:30:00', 1000.0)
    for dia in ('2026-09-28', '2026-09-29'):                 # días largos
        for h in range(8, 20):
            _venta(db, f'{dia} {h:02d}:30:00', 500.0 if h != 15 else 50.0)
    a = db.get_analisis_periodo('2026-09-27', '2026-10-04')
    flojas = ind.horas_flojas(a)
    assert flojas[0]['franja'] == '15:00 a 16:00'            # la más floja de verdad
    assert flojas[0]['dias_abierto'] == 2
    # el promedio de la hora 10 se calcula entre los 4 días que abrían a esa hora
    h10 = [h for h in a['horas'] if h['hora'] == 10][0]
    assert h10['dias_abierto'] == 4
    assert h10['promedio'] == pytest.approx((1000 * 2 + 500 * 2) / 4)
    # una hora en que nunca se abrió (ej. 22) no aparece
    assert all(h['hora'] != 22 for h in a['horas'])


def test_hora_abierta_sin_ventas_cuenta_como_la_mas_floja(db):
    # abre de 8 a 12 pero entre las 10 y las 11 no vendió nada
    for dia in ('2026-10-01', '2026-10-02'):
        for h in (8, 9, 11, 12):
            _venta(db, f'{dia} {h:02d}:10:00', 1000.0)
    a = db.get_analisis_periodo('2026-10-01', '2026-10-02')
    flojas = ind.horas_flojas(a)
    assert flojas[0]['franja'] == '10:00 a 11:00'
    assert flojas[0]['promedio'] == 0 and flojas[0]['ventas'] == 0


# ===== Con qué se compara =====

def test_modos_de_comparacion(db):
    _venta(db, '2026-10-05 10:00:00', 100.0)
    a = db.get_analisis_periodo('2026-10-01', '2026-10-22')
    assert (a['anterior_desde'], a['anterior_hasta']) == ('2026-09-09', '2026-09-30')
    a = db.get_analisis_periodo('2026-10-01', '2026-10-22', 'mes_anterior')
    assert (a['anterior_desde'], a['anterior_hasta']) == ('2026-09-01', '2026-09-22')
    a = db.get_analisis_periodo('2026-10-19', '2026-10-22', 'semana_anterior')
    assert (a['anterior_desde'], a['anterior_hasta']) == ('2026-10-12', '2026-10-15')
    # fin de mes: 31/03 vuelve al último día de febrero
    a = db.get_analisis_periodo('2027-03-01', '2027-03-31', 'mes_anterior')
    assert (a['anterior_desde'], a['anterior_hasta']) == ('2027-02-01', '2027-02-28')


def test_si_el_periodo_anterior_empieza_antes_de_los_datos_no_se_compara(db):
    # los datos empiezan el 25/08
    for dia in ('2026-08-25', '2026-08-26', '2026-09-05', '2026-09-10'):
        _venta(db, f'{dia} 10:00:00', 1000.0)
    # septiembre completo se compararía con el 2/08 al 31/08: incompleto
    a = db.get_analisis_periodo('2026-09-01', '2026-09-30')
    assert a['anterior_completo'] is False
    k = ind.calcular_indicadores(a)
    assert k['ventas_por_dia'][1] is None and k['cant_por_dia'][1] is None
    assert k['ticket'][1] is None
    # un período cuyo anterior sí tiene datos completos se compara normal
    a = db.get_analisis_periodo('2026-09-05', '2026-09-10', 'anterior')
    assert a['anterior_desde'] == '2026-08-30'               # ya hay datos desde el 25/08
    assert a['anterior_completo'] is True
    # el mismo tramo del mes anterior (5/08 al 30/08) empieza antes: no sirve
    a = db.get_analisis_periodo('2026-09-05', '2026-09-30', 'mes_anterior')
    assert a['anterior_completo'] is False
