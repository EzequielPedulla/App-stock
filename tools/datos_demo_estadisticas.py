"""Carga (o borra) datos de PRUEBA para ver y probar la Estadística de
productos y la venta por peso: panes por kilo, facturas por unidad, otros
productos y 90 días de ventas con un patrón realista (más movimiento los
viernes y sábados, domingo hasta el mediodía, algún día cerrado), más tres
grupos ("Pan fresco (demo)", "Facturas (demo)", "Todo el pan (demo)").

    python tools/datos_demo_estadisticas.py            # carga los datos
    python tools/datos_demo_estadisticas.py --borrar   # los saca

Usa la base de siempre (APP_STOCK_DB_PATH si está definida). Cerrá la app
antes de correrlo. Los productos demo tienen código DEMO...; las ventas se
cuentan en Reportes y Caja como cualquier venta, por eso conviene borrarlas
cuando termines de probar. No toca el stock."""
import os
import random
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models.database import Database  # noqa: E402
from app.models.product import Product  # noqa: E402

PREFIJO = "DEMO"
GRUPOS = ("Pan fresco (demo)", "Facturas (demo)", "Todo el pan (demo)")

# (código, nombre, precio, unidad)
PANES_KG = [
    ("DEMO-P1", "PAN FRANCES", 4500.0, 'kg'),
    ("DEMO-P2", "PAN DE SALVADO", 5200.0, 'kg'),
    ("DEMO-P3", "PAN DE MIGA CASERO", 5800.0, 'kg'),
]
FACTURAS = [
    ("DEMO-F1", "MEDIALUNA DE MANTECA", 700.0, 'u'),
    ("DEMO-F2", "FACTURA SURTIDA", 650.0, 'u'),
    ("DEMO-F3", "BOLLO DE CREMA", 800.0, 'u'),
]
OTROS = [
    ("DEMO-O1", "PAN LACTAL BLANCO GRANDE", 2100.0, 'u'),
    ("DEMO-O2", "GASEOSA COLA 1.5L", 3200.0, 'u'),
    ("DEMO-O3", "LECHE ENTERA 1L", 1600.0, 'u'),
    ("DEMO-O4", "YERBA MATE 500G", 4200.0, 'u'),
    ("DEMO-O5", "GALLETITAS DE AGUA", 1800.0, 'u'),
    ("DEMO-O6", "FIAMBRE JAMON COCIDO", 12500.0, 'kg'),
]
# movimiento relativo de cada día de la semana (lunes=0)
FACTOR_DIA = {0: 0.8, 1: 0.8, 2: 0.9, 3: 1.0, 4: 1.3, 5: 1.6, 6: 0.7}


def borrar(db) -> tuple:
    ids = [r['id'] for r in db.execute_query(
        "SELECT id FROM products WHERE barcode LIKE ?", (PREFIJO + '%',))]
    ventas = 0
    if ids:
        marcas = ",".join("?" for _ in ids)
        for r in db.execute_query(
                f"SELECT DISTINCT sale_id FROM sale_details "
                f"WHERE product_id IN ({marcas})", tuple(ids)):
            db.cursor.execute("DELETE FROM sale_details WHERE sale_id = ?",
                              (r['sale_id'],))
            db.cursor.execute("DELETE FROM sale_payments WHERE sale_id = ?",
                              (r['sale_id'],))
            db.cursor.execute("DELETE FROM sales WHERE id = ?", (r['sale_id'],))
            ventas += 1
        db.cursor.execute(
            f"DELETE FROM grupo_producto_items WHERE product_id IN ({marcas})",
            tuple(ids))
        db.cursor.execute(
            f"DELETE FROM products WHERE id IN ({marcas})", tuple(ids))
    for nombre in GRUPOS:
        db.cursor.execute(
            "DELETE FROM grupo_producto_items WHERE grupo_id IN "
            "(SELECT id FROM grupos_producto WHERE nombre = ?)", (nombre,))
        db.cursor.execute(
            "DELETE FROM grupos_producto WHERE nombre = ?", (nombre,))
    db.connection.commit()
    return len(ids), ventas


def cargar(db, dias: int = 90) -> dict:
    if db.execute_query("SELECT 1 FROM products WHERE barcode LIKE ?",
                        (PREFIJO + '%',)):
        raise SystemExit("Ya hay datos demo. Borralos primero con --borrar.")
    rnd = random.Random(11)
    ids = {}
    for codigo, nombre, precio, unidad in PANES_KG + FACTURAS + OTROS:
        db.add_product(Product(codigo, nombre, precio, 50, unidad=unidad))
        ids[codigo] = db.get_product_by_barcode(codigo).id
    precios = {c: p for c, _, p, _ in PANES_KG + FACTURAS + OTROS}

    def grupo(nombre, codigos):
        gid = db.add_grupo(nombre)
        db.set_productos_grupo(gid, [ids[c] for c in codigos])

    grupo(GRUPOS[0], [c for c, *_ in PANES_KG])
    grupo(GRUPOS[1], [c for c, *_ in FACTURAS])
    grupo(GRUPOS[2], [c for c, *_ in PANES_KG] + ["DEMO-O1"])

    hoy = date.today()
    cerrados = {hoy - timedelta(days=n) for n in (23, 47)}      # dos "feriados"
    ventas = 0
    for n in range(dias, -1, -1):
        d = hoy - timedelta(days=n)
        if d in cerrados:
            continue
        # tendencia: la venta fue creciendo de a poco en los 90 días
        tendencia = 0.85 + 0.3 * (dias - n) / dias
        cantidad_ventas = max(6, int(rnd.gauss(26, 4) * FACTOR_DIA[d.weekday()]
                                     * tendencia))
        hora_max = 13 if d.weekday() == 6 else 19
        for _ in range(cantidad_ventas):
            hora = rnd.choices(
                range(8, hora_max), weights=[3, 4, 3, 2, 2, 3, 3, 4, 5, 4, 3]
                [:hora_max - 8])[0]
            fecha = (f"{d.isoformat()} {hora:02d}:{rnd.randint(0, 59):02d}:"
                     f"{rnd.randint(0, 59):02d}")
            lineas = []
            if rnd.random() < 0.55:                             # pan por peso
                codigo = rnd.choices([p[0] for p in PANES_KG],
                                     weights=[6, 2, 1])[0]
                if rnd.random() < 0.4:                          # "$1000 de pan"
                    pesos = rnd.choice([500, 1000, 1500, 2000, 3000])
                    kg = round(pesos / precios[codigo], 6)
                else:
                    kg = rnd.choice([0.25, 0.35, 0.5, 0.75, 1, 1.5, 2])
                lineas.append((codigo, kg))
            if rnd.random() < 0.3:                              # facturas
                lineas.append((rnd.choice([f[0] for f in FACTURAS]),
                               rnd.choice([2, 3, 4, 6, 12])))
            if rnd.random() < 0.5 or not lineas:                # otros
                codigo = rnd.choice([o[0] for o in OTROS])
                cant = (rnd.choice([0.1, 0.2, 0.25]) if codigo == "DEMO-O6"
                        else rnd.randint(1, 3))
                lineas.append((codigo, cant))
            total = round(sum(q * precios[c] for c, q in lineas), 2)
            metodo = rnd.choices(['efectivo', 'transferencia', 'posnet'],
                                 weights=[6, 3, 1])[0]
            sid = db.add_sale(fecha, total, total, 0.0, metodo, commit=False)
            for codigo, q in lineas:
                db.add_sale_detail(sid, ids[codigo], q, precios[codigo],
                                   commit=False)
            ventas += 1
        db.connection.commit()
    return {'productos': len(ids), 'ventas': ventas}


if __name__ == "__main__":
    base = Database()
    if "--borrar" in sys.argv:
        productos, ventas = borrar(base)
        print(f"Se borraron {productos} productos demo, {ventas} ventas y "
              "los grupos demo.")
    else:
        r = cargar(base)
        print(f"Listo: {r['productos']} productos demo, {r['ventas']} ventas "
              "de los últimos 90 días y 3 grupos.")
        print("Abrí la app: Reportes > Estadística de productos.")
