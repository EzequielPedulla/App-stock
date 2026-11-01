"""Carga (o borra) unos clientes de PRUEBA con compras fiadas, pagos y
ajustes, para probar la pantalla de Fiados sin tener que inventar todo a
mano.

    python tools/clientes_demo.py            # carga los clientes demo
    python tools/clientes_demo.py --borrar   # los saca (con sus ventas)

Usa la base de siempre (APP_STOCK_DB_PATH si está definida). Cerrá la app
antes de correrlo. Los clientes demo llevan "[DEMO]" en las notas; no se
toca el stock de los productos."""
import os
import random
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models.database import Database  # noqa: E402

MARCA = "[DEMO]"


def _fecha(dias_atras: int, hora: str = "10:30:00") -> str:
    d = datetime.now() - timedelta(days=dias_atras)
    return f"{d.strftime('%Y-%m-%d')} {hora}"


def _productos(db, n: int = 80) -> list:
    return db.execute_query(
        "SELECT id, price FROM products WHERE barcode NOT LIKE 'VAR%' "
        "AND archivado = 0 AND price > 0 ORDER BY id LIMIT ?", (n,))


def _compra(db, cliente_id, dias_atras, productos, rnd, mixto_efectivo=0.0):
    """Una venta fiada (o fiada en parte) con 1 a 4 productos al azar."""
    items = []
    for p in rnd.sample(productos, rnd.randint(1, 4)):
        items.append((p['id'], rnd.randint(1, 3), float(p['price'])))
    total = round(sum(q * pr for _, q, pr in items), 2)
    fecha = _fecha(dias_atras)
    if mixto_efectivo > 0:
        mixto_efectivo = min(mixto_efectivo, total / 2)
        mixto_efectivo = round(mixto_efectivo)
        sale_id = db.add_sale(
            fecha, total, mixto_efectivo, 0.0, 'mixto',
            [{'method': 'efectivo', 'amount': mixto_efectivo},
             {'method': 'fiado', 'amount': round(total - mixto_efectivo, 2)}],
            commit=False, cliente_id=cliente_id)
    else:
        sale_id = db.add_sale(fecha, total, 0.0, 0.0, 'fiado', None,
                              commit=False, cliente_id=cliente_id)
    for pid, q, pr in items:
        db.add_sale_detail(sale_id, pid, q, pr, commit=False)
    db.connection.commit()
    return total


def _pago(db, cliente_id, monto, dias_atras, forma='efectivo', nota=''):
    db.cursor.execute(
        "INSERT INTO pagos_cliente (cliente_id, monto, forma_pago, fecha, "
        "nota) VALUES (?, ?, ?, ?, ?)",
        (cliente_id, monto, forma, _fecha(dias_atras, "17:15:00"), nota))
    db.connection.commit()


def _ajuste(db, cliente_id, monto, motivo, dias_atras):
    db.cursor.execute(
        "INSERT INTO ajustes_cliente (cliente_id, monto, motivo, fecha) "
        "VALUES (?, ?, ?, ?)",
        (cliente_id, monto, motivo, _fecha(dias_atras, "12:00:00")))
    db.connection.commit()


def _saldo(db, cliente_id) -> float:
    return db.get_cliente(cliente_id)['saldo']


def borrar(db) -> int:
    ids = [c['id'] for c in db.execute_query(
        "SELECT id FROM clientes WHERE notas LIKE ?", (f"%{MARCA}%",))]
    for cid in ids:
        ventas = [v['id'] for v in db.execute_query(
            "SELECT id FROM sales WHERE cliente_id = ?", (cid,))]
        for sid in ventas:
            db.cursor.execute("DELETE FROM sale_details WHERE sale_id = ?", (sid,))
            db.cursor.execute("DELETE FROM sale_payments WHERE sale_id = ?", (sid,))
            db.cursor.execute("DELETE FROM sales WHERE id = ?", (sid,))
        db.cursor.execute("DELETE FROM pagos_cliente WHERE cliente_id = ?", (cid,))
        db.cursor.execute("DELETE FROM ajustes_cliente WHERE cliente_id = ?", (cid,))
        db.cursor.execute("DELETE FROM clientes WHERE id = ?", (cid,))
    db.connection.commit()
    return len(ids)


def cargar(db) -> list:
    productos = _productos(db)
    if len(productos) < 4:
        raise SystemExit("Hacen falta al menos 4 productos cargados.")
    rnd = random.Random(7)               # mismos datos cada vez
    nota = f"{MARCA} cliente de prueba"
    resumen = []

    def cliente(nombre, tel, **kw):
        return db.add_cliente(nombre, tel, notas=nota, **kw)

    # 1) Al día: fió y fue pagando de a poco
    c = cliente("María González", "11 5555-0101", limite=50000)
    _compra(db, c, 20, productos, rnd)
    _compra(db, c, 12, productos, rnd)
    _pago(db, c, 3000, 9)
    _compra(db, c, 4, productos, rnd)
    resumen.append("María González: compras recientes y un pago parcial")

    # 2) Deuda vieja: hace más de 30 días que no paga (aviso naranja)
    c = cliente("Carlos Pérez", "11 5555-0102")
    _compra(db, c, 75, productos, rnd)
    _pago(db, c, 2000, 62)
    _compra(db, c, 58, productos, rnd)
    resumen.append("Carlos Pérez: sin pagar hace 62 días (aviso de deuda vieja)")

    # 3) Saldó todo: "Fiado actual" vuelve a $0 y queda el histórico
    c = cliente("Lucía Fernández", "11 5555-0103")
    t = _compra(db, c, 30, productos, rnd)
    t += _compra(db, c, 24, productos, rnd)
    _pago(db, c, t, 15, 'transferencia', 'Saldó todo')
    resumen.append("Lucía Fernández: cuenta saldada (Fiado actual en $0)")

    # 4) Pasa su límite (el límite es solo un aviso)
    c = cliente("Jorge Ramírez", "11 5555-0104", limite=15000)
    for d in (18, 11, 6, 2):
        _compra(db, c, d, productos, rnd)
    resumen.append("Jorge Ramírez: pasó su límite de $15.000")

    # 5) Con deuda anterior de antes de usar la app
    c = cliente("Ana Torres", "11 5555-0105", saldo_inicial=18500)
    _compra(db, c, 9, productos, rnd)
    _pago(db, c, 5000, 5)
    resumen.append("Ana Torres: deuda anterior de $18.500 + compras + pago")

    # 6) Fiado parcial: parte en efectivo y parte a cuenta
    c = cliente("Pedro Suárez", "11 5555-0106")
    _compra(db, c, 7, productos, rnd, mixto_efectivo=2000)
    _compra(db, c, 3, productos, rnd, mixto_efectivo=1500)
    resumen.append("Pedro Suárez: compras pagadas en parte y fiadas en parte")

    # 7) Con ajustes de saldo (uno sumando y uno restando)
    c = cliente("Sofía Díaz", "11 5555-0107")
    _compra(db, c, 25, productos, rnd)
    _ajuste(db, c, 1200, "Compra que no se anotó", 20)
    _ajuste(db, c, -500, "Diferencia con mis anotaciones", 14)
    _pago(db, c, 1000, 10)
    resumen.append("Sofía Díaz: ajuste +$1.200 y ajuste -$500")

    # 8) Saldó y volvió a fiar: el período nuevo arranca de cero
    c = cliente("Raúl Medina", "11 5555-0108", limite=30000)
    t = _compra(db, c, 40, productos, rnd)
    _pago(db, c, t, 33, 'efectivo', 'Pagó todo')
    _compra(db, c, 8, productos, rnd)
    _compra(db, c, 1, productos, rnd)
    resumen.append("Raúl Medina: saldó hace 33 días y volvió a fiar")
    return resumen


if __name__ == "__main__":
    base = Database()
    if "--borrar" in sys.argv:
        print(f"Se borraron {borrar(base)} clientes demo con sus compras.")
    else:
        if base.execute_query(
                "SELECT 1 FROM clientes WHERE notas LIKE ?", (f"%{MARCA}%",)):
            raise SystemExit("Ya hay clientes demo. Borralos primero con "
                             "--borrar si querés volver a cargarlos.")
        for linea in cargar(base):
            print("•", linea)
        print("Listo. Abrí la app y mirá la pestaña Fiados.")
