"""El pago de bolsillo del dueño es un gasto del negocio (aunque no salga
plata del cajón en ese momento); el retiro del dueño no lo es."""

import pytest

from app.controllers.caja_controller import CajaController
from app.models import database as database_module
from app.models.database import Database


@pytest.fixture
def caja():
    # Solo se usan los cálculos puros del controlador (sin ventana)
    return CajaController.__new__(CajaController)


def mov(tipo, monto, forma='efectivo'):
    return {'tipo': tipo, 'monto': monto, 'forma_pago': forma}


VENTAS = {'efectivo': 10000.0, 'transferencia': 2000.0, 'posnet': 500.0,
          'fiado': 700.0}


def test_el_bolsillo_resta_del_resultado_del_dia(caja):
    movs = [mov('gasto', 1000), mov('bolsillo', 3000)]
    # vendido 12.500 - gastos 1.000 - bolsillo 3.000
    assert caja._calcular_resultado_dia(movs, VENTAS) == 8500.0


def test_el_retiro_no_resta_del_resultado(caja):
    movs = [mov('gasto', 1000), mov('retiro', 5000)]
    assert caja._calcular_resultado_dia(movs, VENTAS) == 11500.0


def test_el_bolsillo_no_toca_el_efectivo_del_cajon(caja):
    sesion = {'fondo_inicial': 1000.0}
    sin = caja._calcular_efectivo_esperado(sesion, [], VENTAS)
    con = caja._calcular_efectivo_esperado(
        sesion, [mov('bolsillo', 3000)], VENTAS)
    assert con == sin == 11000.0              # fondo + ventas en efectivo
    # el retiro y el gasto en efectivo sí lo bajan
    assert caja._calcular_efectivo_esperado(
        sesion, [mov('gasto', 1000), mov('retiro', 2000)], VENTAS) == 8000.0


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


def test_el_resumen_por_periodo_cuenta_el_bolsillo_como_gasto(db):
    db.add_sale('2026-10-01 10:00:00', 10000.0, 10000.0, 0.0, 'efectivo')
    db.create_caja_sesion('2026-10-01', 0.0)
    ses = db.get_caja_sesion_by_fecha('2026-10-01')
    db.add_caja_movimiento(ses['id'], 'gasto', 'Luz', 1000.0, 'efectivo')
    db.add_caja_movimiento(ses['id'], 'bolsillo', 'Pedido', 3000.0, 'efectivo')
    db.add_caja_movimiento(ses['id'], 'retiro', 'Retiro', 4000.0, 'efectivo')
    t = db.get_resumen_periodo('2026-10-01', '2026-10-01')['totales']
    assert t['gastos'] == 4000.0              # 1.000 + 3.000 de bolsillo
    assert t['bolsillo'] == 3000.0
    assert t['retiros'] == 4000.0
    assert t['resultado'] == 10000.0 - 4000.0  # el retiro no resta


def test_un_pedido_pagado_de_bolsillo_cuenta_como_gasto_del_dia(db, caja):
    prov = db.get_or_create_proveedor('Distribuidora')
    pid = db.add_pedido(prov, '2026-10-01', 1000.0)
    db.recibir_pedido(pid, 1200.0, 'bolsillo')
    ses = db._get_or_create_caja_sesion_hoy()
    movs = db.get_caja_movimientos(ses['id'])
    assert caja._totales_movimientos(movs)['total_bolsillo'] == 1200.0
    assert caja._calcular_resultado_dia(movs, VENTAS) == 12500.0 - 1200.0
