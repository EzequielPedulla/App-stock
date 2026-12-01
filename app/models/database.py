import calendar
import sqlite3
import unicodedata
from datetime import datetime, timedelta
from .product import Product
from config import DB_PATH
from app.utils import texto_cantidad


def _normalizar(texto) -> str:
    """Minúsculas y sin tildes, para buscar 'jose' y encontrar 'José'."""
    if texto is None:
        return ''
    sin_tildes = unicodedata.normalize('NFD', str(texto))
    return ''.join(
        c for c in sin_tildes if unicodedata.category(c) != 'Mn').lower()


class Database:
    _instance = None
    _connection = None

    def __new__(cls):
        """Implementa el patrón Singleton para asegurar una única instancia."""
        if cls._instance is None:
            cls._instance = super(Database, cls).__new__(cls)
        return cls._instance

    def __init__(self):
        """Inicializa la conexión solo si no existe."""
        if Database._connection is None:
            Database._connection = sqlite3.connect(str(DB_PATH))
            Database._connection.row_factory = sqlite3.Row
            Database._connection.create_function('norm', 1, _normalizar)
            Database._connection.execute('PRAGMA foreign_keys = ON')
            self.connection = Database._connection
            self.cursor = self.connection.cursor()
            self.create_tables()
        else:
            self.connection = Database._connection
            self.cursor = self.connection.cursor()

    def create_tables(self):
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                barcode VARCHAR(20) UNIQUE NOT NULL,
                name VARCHAR(100) NOT NULL,
                price REAL NOT NULL,
                stock INTEGER DEFAULT 0
            )
        ''')

        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date DATETIME NOT NULL,
                total REAL NOT NULL,
                paid REAL NOT NULL,
                `change` REAL NOT NULL,
                payment_method VARCHAR(20) NOT NULL DEFAULT 'efectivo',
                status VARCHAR(20) DEFAULT 'active',
                cancelled_at DATETIME NULL,
                cancellation_reason TEXT NULL
            )
        ''')

        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS sale_details (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sale_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price REAL NOT NULL,
                FOREIGN KEY (sale_id) REFERENCES sales(id),
                FOREIGN KEY (product_id) REFERENCES products(id)
            )
        ''')

        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS sale_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sale_id INTEGER NOT NULL,
                payment_method VARCHAR(20) NOT NULL,
                amount REAL NOT NULL,
                FOREIGN KEY (sale_id) REFERENCES sales(id)
            )
        ''')

        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS caja_sesiones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha DATE NOT NULL UNIQUE,
                fondo_inicial REAL NOT NULL DEFAULT 0,
                efectivo_contado REAL NULL,
                cerrada INTEGER NOT NULL DEFAULT 0,
                cerrada_at DATETIME NULL
            )
        ''')

        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS caja_movimientos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sesion_id INTEGER NOT NULL,
                tipo VARCHAR(20) NOT NULL,
                descripcion VARCHAR(200) NOT NULL,
                monto REAL NOT NULL,
                fecha DATETIME NOT NULL,
                forma_pago VARCHAR(20) NOT NULL DEFAULT 'efectivo',
                FOREIGN KEY (sesion_id) REFERENCES caja_sesiones(id)
            )
        ''')

        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS clientes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre VARCHAR(100) NOT NULL,
                telefono VARCHAR(30) NOT NULL DEFAULT '',
                dni VARCHAR(20) NOT NULL DEFAULT '',
                direccion VARCHAR(150) NOT NULL DEFAULT '',
                notas TEXT NOT NULL DEFAULT '',
                limite REAL NULL,
                saldo_inicial REAL NOT NULL DEFAULT 0,
                activo INTEGER NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL
            )
        ''')

        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS pagos_cliente (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente_id INTEGER NOT NULL,
                monto REAL NOT NULL,
                forma_pago VARCHAR(20) NOT NULL DEFAULT 'efectivo',
                fecha DATETIME NOT NULL,
                nota VARCHAR(200) NOT NULL DEFAULT '',
                movimiento_id INTEGER NULL,
                FOREIGN KEY (cliente_id) REFERENCES clientes(id)
            )
        ''')

        # Grupos de productos para seguir su venta (ej. "Pan")
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS grupos_producto (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre VARCHAR(60) NOT NULL UNIQUE
            )
        ''')
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS grupo_producto_items (
                grupo_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                PRIMARY KEY (grupo_id, product_id),
                FOREIGN KEY (grupo_id) REFERENCES grupos_producto(id),
                FOREIGN KEY (product_id) REFERENCES products(id)
            )
        ''')

        # Atajos de Ventas: un número corto elegido por el dueño que, al
        # escribirlo en el código de barras, vale como ese producto.
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS atajos_codigos (
                codigo VARCHAR(6) PRIMARY KEY,
                product_id INTEGER NOT NULL UNIQUE,
                FOREIGN KEY (product_id) REFERENCES products(id)
            )
        ''')

        # Ajustes de saldo: monto con signo (+ suma a la deuda, - la baja)
        # y el motivo. No se borran: se anulan, así queda el registro.
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS ajustes_cliente (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente_id INTEGER NOT NULL,
                monto REAL NOT NULL,
                motivo VARCHAR(200) NOT NULL,
                fecha DATETIME NOT NULL,
                anulado INTEGER NOT NULL DEFAULT 0,
                anulado_fecha DATETIME NULL,
                FOREIGN KEY (cliente_id) REFERENCES clientes(id)
            )
        ''')

        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS pedidos_pagos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pedido_id INTEGER NOT NULL,
                forma_pago VARCHAR(20) NOT NULL,
                monto REAL NOT NULL,
                movimiento_id INTEGER NULL,
                FOREIGN KEY (pedido_id) REFERENCES pedidos(id)
            )
        ''')

        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS nombres_cartel (
                product_id INTEGER PRIMARY KEY,
                nombre VARCHAR(120) NOT NULL
            )
        ''')

        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS config (
                key VARCHAR(50) PRIMARY KEY,
                value TEXT NOT NULL
            )
        ''')

        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS proveedores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre VARCHAR(100) NOT NULL,
                telefono VARCHAR(30) NOT NULL DEFAULT '',
                activo INTEGER NOT NULL DEFAULT 1
            )
        ''')

        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS pedidos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                proveedor_id INTEGER NOT NULL,
                fecha_estimada DATE NOT NULL,
                monto_estimado REAL NOT NULL DEFAULT 0,
                nota VARCHAR(200) NOT NULL DEFAULT '',
                estado VARCHAR(20) NOT NULL DEFAULT 'pendiente',
                monto_final REAL NULL,
                forma_pago VARCHAR(20) NULL,
                fecha_recibido DATETIME NULL,
                movimiento_id INTEGER NULL,
                tipo VARCHAR(20) NOT NULL DEFAULT 'pedido',
                repetir VARCHAR(20) NOT NULL DEFAULT 'no',
                siguiente_id INTEGER NULL,
                created_at DATETIME NOT NULL,
                FOREIGN KEY (proveedor_id) REFERENCES proveedores(id)
            )
        ''')

        self._migrate_add_payment_method_column()
        self._migrate_add_forma_pago_column()
        self._migrate_add_cliente_id_column()
        self._migrate_add_saldo_inicial_column()
        self._migrate_add_pedidos_servicio_columns()
        self._migrate_add_producto_archivado()
        self._migrate_add_producto_unidad()
        self.connection.commit()

    def _migrate_add_payment_method_column(self):
        """Agrega payment_method a bases creadas antes de que existiera esta
        columna (CREATE TABLE IF NOT EXISTS no la agrega sola)."""
        self.cursor.execute("PRAGMA table_info(sales)")
        columns = [row[1] for row in self.cursor.fetchall()]
        if 'payment_method' not in columns:
            self.cursor.execute(
                "ALTER TABLE sales ADD COLUMN payment_method "
                "VARCHAR(20) NOT NULL DEFAULT 'efectivo'"
            )

    def _migrate_add_forma_pago_column(self):
        """Agrega forma_pago a caja_movimientos creadas antes de que
        existiera esta columna."""
        self.cursor.execute("PRAGMA table_info(caja_movimientos)")
        columns = [row[1] for row in self.cursor.fetchall()]
        if 'forma_pago' not in columns:
            self.cursor.execute(
                "ALTER TABLE caja_movimientos ADD COLUMN forma_pago "
                "VARCHAR(20) NOT NULL DEFAULT 'efectivo'"
            )

    def _migrate_add_pedidos_servicio_columns(self):
        """Agrega a pedidos el tipo (pedido a proveedor o servicio/pago), la
        repetición (no/semanal/mensual) y el vínculo con el siguiente que se
        crea solo, en bases anteriores a los recordatorios de pagos."""
        self.cursor.execute("PRAGMA table_info(pedidos)")
        columns = [row[1] for row in self.cursor.fetchall()]
        if not columns:
            return
        if 'tipo' not in columns:
            self.cursor.execute(
                "ALTER TABLE pedidos ADD COLUMN tipo VARCHAR(20) "
                "NOT NULL DEFAULT 'pedido'")
        if 'repetir' not in columns:
            self.cursor.execute(
                "ALTER TABLE pedidos ADD COLUMN repetir VARCHAR(20) "
                "NOT NULL DEFAULT 'no'")
        if 'siguiente_id' not in columns:
            self.cursor.execute(
                "ALTER TABLE pedidos ADD COLUMN siguiente_id INTEGER NULL")

    def _migrate_add_producto_unidad(self):
        """Agrega products.unidad: 'u' (por unidad) o 'kg' (se vende por
        peso: el precio es por kilo y la cantidad puede ser decimal)."""
        self.cursor.execute("PRAGMA table_info(products)")
        columns = [row[1] for row in self.cursor.fetchall()]
        if 'unidad' not in columns:
            self.cursor.execute(
                "ALTER TABLE products ADD COLUMN unidad VARCHAR(5) "
                "NOT NULL DEFAULT 'u'")

    def _migrate_add_producto_archivado(self):
        """Agrega products.archivado: un producto con ventas no se puede
        borrar de verdad (rompería el historial), se archiva."""
        self.cursor.execute("PRAGMA table_info(products)")
        columns = [row[1] for row in self.cursor.fetchall()]
        if 'archivado' not in columns:
            self.cursor.execute(
                "ALTER TABLE products ADD COLUMN archivado INTEGER "
                "NOT NULL DEFAULT 0")

    def _migrate_add_saldo_inicial_column(self):
        """Agrega saldo_inicial a clientes (la deuda que ya tenían anotada en
        el cuaderno de papel cuando se cargaron en la app)."""
        self.cursor.execute("PRAGMA table_info(clientes)")
        columns = [row[1] for row in self.cursor.fetchall()]
        if 'saldo_inicial' not in columns:
            self.cursor.execute(
                "ALTER TABLE clientes ADD COLUMN saldo_inicial REAL "
                "NOT NULL DEFAULT 0")

    def _migrate_add_cliente_id_column(self):
        """Agrega cliente_id a sales (a quién se le fió la venta) en bases
        creadas antes de que existiera el cuaderno de fiados."""
        self.cursor.execute("PRAGMA table_info(sales)")
        columns = [row[1] for row in self.cursor.fetchall()]
        if 'cliente_id' not in columns:
            self.cursor.execute(
                "ALTER TABLE sales ADD COLUMN cliente_id INTEGER NULL "
                "REFERENCES clientes(id)")

    def add_product(self, product, commit=True):
        self.cursor.execute('''
            INSERT INTO products (barcode, name, price, stock, unidad)
            VALUES (?, ?, ?, ?, ?)
        ''', (product.barcode, product.name, product.price, product.stock,
              getattr(product, 'unidad', 'u')))
        if commit:
            self.connection.commit()

    def get_all_products(self):
        self.cursor.execute('SELECT * FROM products WHERE archivado = 0')
        rows = self.cursor.fetchall()
        return [Product.from_db_dict(dict(row)) for row in rows]

    def update_product(self, product, commit=True):
        self.cursor.execute('''
            UPDATE products
            SET barcode=?, name=?, price=?, stock=?, unidad=?
            WHERE id=?
        ''', (product.barcode, product.name, product.price, product.stock,
              getattr(product, 'unidad', 'u'), product.id))
        if commit:
            self.connection.commit()

    def delete_product(self, product_id) -> bool:
        """Borra el producto. Si ya se vendió (o está en algún pedido de
        venta) no se puede borrar sin romper el historial: se archiva (deja
        de aparecer y libera su código de barras). Devuelve True si se
        borró del todo, False si quedó archivado."""
        try:
            self.cursor.execute(
                'DELETE FROM products WHERE id=?', (product_id,))
            self.connection.commit()
            return True
        except sqlite3.IntegrityError:
            self.connection.rollback()
            self.cursor.execute(
                "UPDATE products SET archivado = 1, "
                "barcode = barcode || '#borrado' || id WHERE id = ?",
                (product_id,))
            self.connection.commit()
            return False

    def get_product_by_id(self, product_id):
        self.cursor.execute(
            'SELECT * FROM products WHERE id=?', (product_id,))
        row = self.cursor.fetchone()
        return Product.from_db_dict(dict(row)) if row else None

    def get_product_by_barcode(self, barcode):
        self.cursor.execute(
            'SELECT * FROM products WHERE barcode=?', (barcode,))
        row = self.cursor.fetchone()
        return Product.from_db_dict(dict(row)) if row else None

    def add_sale(self, date: str, total: float, paid: float, change: float,
                 payment_method: str = 'efectivo', payments: list = None,
                 commit=True, cliente_id: int = None) -> int:
        """Registra una venta. `payments` es opcional y sirve para ventas
        pagadas con más de un método a la vez (ej. parte efectivo, parte
        transferencia): una lista de {'method': str, 'amount': float}. En
        ese caso `payment_method` debe ser 'mixto', y el detalle de cada
        pago se guarda aparte en sale_payments. Una venta total o
        parcialmente fiada ('fiado', o 'mixto' con una parte 'fiado') lleva
        `cliente_id`: a quién se le anotó lo que quedó sin cobrar."""
        self.cursor.execute(
            '''INSERT INTO sales (date, total, paid, `change`, payment_method,
                                  cliente_id)
               VALUES (?, ?, ?, ?, ?, ?)''',
            (date, total, paid, change, payment_method, cliente_id)
        )
        sale_id = self.cursor.lastrowid
        if payments:
            for p in payments:
                self.cursor.execute(
                    '''INSERT INTO sale_payments (sale_id, payment_method, amount)
                       VALUES (?, ?, ?)''',
                    (sale_id, p['method'], p['amount'])
                )
        if commit:
            self.connection.commit()
        return sale_id

    def add_sale_detail(self, sale_id: int, product_id: int, quantity: int, unit_price: float, commit=True) -> None:
        self.cursor.execute(
            '''INSERT INTO sale_details (sale_id, product_id, quantity, unit_price) VALUES (?, ?, ?, ?)''',
            (sale_id, product_id, quantity, unit_price)
        )
        if commit:
            self.connection.commit()

    def execute_query(self, query, params=None):
        """Ejecuta una consulta SELECT y retorna los resultados como lista de diccionarios"""
        try:
            cursor = self.connection.cursor()
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            result = [dict(row) for row in cursor.fetchall()]
            cursor.close()
            return result
        except Exception as e:
            print(f"Error en consulta: {e}")
            return []

    def cancel_sale(self, sale_id: int, reason: str = "Sin especificar") -> bool:
        """
        Anula una venta y reintegra el stock.

        Args:
            sale_id: ID de la venta a anular
            reason: Motivo de la anulación

        Returns:
            bool: True si se anuló correctamente, False en caso contrario
        """
        try:
            # Verificar que la venta existe y está activa
            query = "SELECT status FROM sales WHERE id = ?"
            result = self.execute_query(query, (sale_id,))

            if not result:
                print(f"Venta {sale_id} no encontrada")
                return False

            if result[0]['status'] == 'cancelled':
                print(f"Venta {sale_id} ya está anulada")
                return False

            # Obtener detalles de la venta para reintegrar stock
            query = """
                SELECT product_id, quantity
                FROM sale_details
                WHERE sale_id = ?
            """
            details = self.execute_query(query, (sale_id,))

            # Reintegrar stock de cada producto (excepto VARIOS), en la misma transacción
            for detail in details:
                product = self.get_product_by_id(detail['product_id'])
                if product and not product.barcode.startswith('VAR'):
                    product.stock += detail['quantity']
                    self.update_product(product, commit=False)

            # Marcar venta como anulada
            now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            update_query = """
                UPDATE sales
                SET status = 'cancelled',
                    cancelled_at = ?,
                    cancellation_reason = ?
                WHERE id = ?
            """
            self.cursor.execute(update_query, (now, reason, sale_id))
            self.connection.commit()

            return True

        except Exception as e:
            print(f"Error al anular venta: {e}")
            self.connection.rollback()
            return False

    def get_caja_sesion_by_fecha(self, fecha: str):
        """Devuelve la sesión de caja de un día (dict) o None si no existe."""
        result = self.execute_query(
            "SELECT * FROM caja_sesiones WHERE fecha = ?", (fecha,))
        return result[0] if result else None

    def get_last_caja_sesion(self):
        """Devuelve la última sesión de caja registrada (dict) o None."""
        result = self.execute_query(
            "SELECT * FROM caja_sesiones ORDER BY fecha DESC LIMIT 1")
        return result[0] if result else None

    def get_caja_sesion_abierta_anterior(self, fecha_hoy: str):
        """Devuelve la sesión sin cerrar más antigua de un día previo a
        `fecha_hoy` (dict) o None. Sirve para avisar que quedó un día sin
        cerrar la caja."""
        result = self.execute_query(
            """SELECT * FROM caja_sesiones
               WHERE cerrada = 0 AND fecha < ?
               ORDER BY fecha ASC LIMIT 1""",
            (fecha_hoy,)
        )
        return result[0] if result else None

    def create_caja_sesion(self, fecha: str, fondo_inicial: float) -> int:
        self.cursor.execute(
            "INSERT INTO caja_sesiones (fecha, fondo_inicial) VALUES (?, ?)",
            (fecha, fondo_inicial)
        )
        self.connection.commit()
        return self.cursor.lastrowid

    def update_caja_fondo_inicial(self, sesion_id: int, fondo_inicial: float) -> None:
        self.cursor.execute(
            "UPDATE caja_sesiones SET fondo_inicial = ? WHERE id = ?",
            (fondo_inicial, sesion_id)
        )
        self.connection.commit()

    def cerrar_caja_sesion(self, sesion_id: int, efectivo_contado: float) -> None:
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        self.cursor.execute(
            """UPDATE caja_sesiones
               SET efectivo_contado = ?, cerrada = 1, cerrada_at = ?
               WHERE id = ?""",
            (efectivo_contado, now, sesion_id)
        )
        self.connection.commit()

    def add_caja_movimiento(self, sesion_id: int, tipo: str, descripcion: str,
                            monto: float, forma_pago: str = 'efectivo') -> int:
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        self.cursor.execute(
            """INSERT INTO caja_movimientos
               (sesion_id, tipo, descripcion, monto, fecha, forma_pago)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (sesion_id, tipo, descripcion, monto, now, forma_pago)
        )
        self.connection.commit()
        return self.cursor.lastrowid

    def update_caja_movimiento(self, movimiento_id: int, descripcion: str,
                               monto: float, forma_pago: str) -> None:
        self.cursor.execute(
            """UPDATE caja_movimientos
               SET descripcion = ?, monto = ?, forma_pago = ?
               WHERE id = ?""",
            (descripcion, monto, forma_pago, movimiento_id)
        )
        self.connection.commit()

    def get_caja_movimientos(self, sesion_id: int) -> list:
        """Devuelve los movimientos del día, el más reciente primero (el
        cargado hace rato queda al final de la lista)."""
        return self.execute_query(
            "SELECT * FROM caja_movimientos WHERE sesion_id = ? ORDER BY id DESC",
            (sesion_id,)
        )

    def delete_caja_movimiento(self, movimiento_id: int) -> None:
        self.cursor.execute(
            "DELETE FROM caja_movimientos WHERE id = ?", (movimiento_id,))
        self.connection.commit()

    def get_numero_venta_del_dia(self, sale_id: int, fecha_dia: str) -> int:
        """Número de orden de una venta dentro de su día (1, 2, 3...), según
        el orden en que se cargaron (por id). No cambia si esa venta u otra
        del mismo día se anula después: se cuenta el lugar que ocupó al
        crearse, no cuántas siguen activas."""
        result = self.execute_query(
            "SELECT COUNT(*) as n FROM sales WHERE date LIKE ? AND id <= ?",
            (f"{fecha_dia}%", sale_id)
        )
        return int(result[0]['n']) if result else 1

    def update_sale_payment_method(self, sale_id: int, payment_method: str,
                                   cliente_id: int = None) -> None:
        """Corrige el método de pago de una venta ya cargada (por si se
        cargó mal al momento de la venta). Solo admite pasar a un método
        simple (no a 'mixto'): si la venta tenía un pago dividido, se
        borran sus filas de sale_payments para que no se sigan sumando
        aparte en get_ventas_totales_por_metodo."""
        # Solo una venta fiada lleva cliente (a quién se le anotó la deuda).
        self.cursor.execute(
            "UPDATE sales SET payment_method = ?, cliente_id = ? WHERE id = ?",
            (payment_method,
             cliente_id if payment_method == 'fiado' else None, sale_id)
        )
        self.cursor.execute(
            "DELETE FROM sale_payments WHERE sale_id = ?", (sale_id,))
        self.connection.commit()

    def get_ventas_totales_por_metodo(self, fecha: str) -> dict:
        """Suma el total de ventas activas de un día, por método de pago.
        Usa `total` (no `paid`): en efectivo es lo que efectivamente queda
        en el cajón (lo que se recibe menos el vuelto que sale del mismo
        cajón, neto = total); en fiado no entra nada de plata todavía.

        Las ventas con un solo método se suman directo desde `sales`. Las
        ventas con pago dividido ('mixto') se suman desde sale_payments,
        que guarda cuánto se pagó con cada método.
        """
        totales = {'efectivo': 0.0, 'transferencia': 0.0,
                  'posnet': 0.0, 'fiado': 0.0}

        result = self.execute_query(
            """SELECT payment_method, COALESCE(SUM(total), 0) as total
               FROM sales
               WHERE status = 'active' AND date LIKE ? AND payment_method != 'mixto'
               GROUP BY payment_method""",
            (f"{fecha}%",)
        )
        for row in result:
            totales[row['payment_method']] = float(row['total'])

        divididos = self.execute_query(
            """SELECT sp.payment_method, COALESCE(SUM(sp.amount), 0) as total
               FROM sale_payments sp
               JOIN sales s ON s.id = sp.sale_id
               WHERE s.status = 'active' AND s.date LIKE ?
               GROUP BY sp.payment_method""",
            (f"{fecha}%",)
        )
        for row in divididos:
            metodo = row['payment_method']
            totales[metodo] = totales.get(metodo, 0.0) + float(row['total'])

        return totales

    def get_ventas_conteo_por_metodo(self, fecha: str) -> dict:
        """Igual que get_ventas_totales_por_metodo, pero además cuenta
        cuántos pagos se hicieron con cada método (Reportes lo usa para el
        resumen del día). Una venta 'mixto' cuenta como un pago por cada
        método que usó, no como una venta entera de un solo método: así
        el resumen queda consistente con cómo Caja separa el efectivo real
        de una venta dividida del resto."""
        resumen = {
            'efectivo': {'cantidad': 0, 'total': 0.0},
            'transferencia': {'cantidad': 0, 'total': 0.0},
            'posnet': {'cantidad': 0, 'total': 0.0},
            'fiado': {'cantidad': 0, 'total': 0.0},
        }

        result = self.execute_query(
            """SELECT payment_method, COUNT(*) as cantidad,
                      COALESCE(SUM(total), 0) as total
               FROM sales
               WHERE status = 'active' AND date LIKE ? AND payment_method != 'mixto'
               GROUP BY payment_method""",
            (f"{fecha}%",)
        )
        for row in result:
            metodo = row['payment_method']
            if metodo in resumen:
                resumen[metodo]['cantidad'] = int(row['cantidad'])
                resumen[metodo]['total'] = float(row['total'])

        divididos = self.execute_query(
            """SELECT sp.payment_method, COUNT(*) as cantidad,
                      COALESCE(SUM(sp.amount), 0) as total
               FROM sale_payments sp
               JOIN sales s ON s.id = sp.sale_id
               WHERE s.status = 'active' AND s.date LIKE ?
               GROUP BY sp.payment_method""",
            (f"{fecha}%",)
        )
        for row in divididos:
            metodo = row['payment_method']
            if metodo not in resumen:
                resumen[metodo] = {'cantidad': 0, 'total': 0.0}
            resumen[metodo]['cantidad'] += int(row['cantidad'])
            resumen[metodo]['total'] += float(row['total'])

        return resumen

    def get_total_cobros_dia(self, fecha: str) -> float:
        """Total cobrado en el día por ventas que habían quedado fiadas
        (cualquier forma de pago). Se une por caja_sesiones.fecha (no por
        la fecha/hora cruda del movimiento) porque un movimiento cargado
        mientras se edita un día anterior sin cerrar queda con la marca de
        tiempo real de cuando se cargó, no la del día de esa sesión."""
        result = self.execute_query(
            """SELECT COALESCE(SUM(cm.monto), 0) as total
               FROM caja_movimientos cm
               JOIN caja_sesiones cs ON cs.id = cm.sesion_id
               WHERE cm.tipo = 'cobro' AND cs.fecha = ?""",
            (fecha,)
        )
        return float(result[0]['total']) if result else 0.0

    def get_cantidad_ventas_dia(self, fecha: str) -> int:
        """Cantidad de ventas activas (no anuladas) de un día que ya se
        cobraron (no cuenta fiado: todavía no entró esa plata), para que
        coincida con el mismo criterio que el total vendido."""
        result = self.execute_query(
            """SELECT COUNT(*) as n FROM sales
               WHERE status = 'active' AND date LIKE ? AND payment_method != 'fiado'""",
            (f"{fecha}%",)
        )
        return int(result[0]['n']) if result else 0

    def get_config(self, key: str):
        """Valor guardado para `key` (texto) o None si no existe."""
        result = self.execute_query(
            "SELECT value FROM config WHERE key = ?", (key,))
        return result[0]['value'] if result else None

    def set_config(self, key: str, value: str) -> None:
        self.cursor.execute(
            "INSERT INTO config (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value))
        self.connection.commit()

    # ===== Cuaderno de fiados =====

    # Cuánto de una venta quedó fiado: todo el total si fue 'fiado', o la
    # parte 'fiado' del detalle si fue un pago dividido ('mixto').
    _FIADO_DE_VENTA = """
        CASE WHEN s.payment_method = 'fiado' THEN s.total
             WHEN s.payment_method = 'mixto' THEN COALESCE((
                 SELECT SUM(sp.amount) FROM sale_payments sp
                 WHERE sp.sale_id = s.id AND sp.payment_method = 'fiado'), 0)
             ELSE 0 END"""

    def add_cliente(self, nombre: str, telefono: str = '', dni: str = '',
                    direccion: str = '', notas: str = '',
                    limite: float = None, saldo_inicial: float = 0.0) -> int:
        """`saldo_inicial` es la deuda que ya tenía anotada en el cuaderno de
        papel: cuenta en lo que debe, pero no es una venta (no aparece en
        Reportes ni en Caja hasta que la pague)."""
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        self.cursor.execute(
            """INSERT INTO clientes
               (nombre, telefono, dni, direccion, notas, limite,
                saldo_inicial, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (nombre, telefono, dni, direccion, notas, limite,
             saldo_inicial, now)
        )
        self.connection.commit()
        return self.cursor.lastrowid

    def update_cliente(self, cliente_id: int, nombre: str, telefono: str,
                       dni: str, direccion: str, notas: str,
                       limite: float = None,
                       saldo_inicial: float = 0.0) -> None:
        self.cursor.execute(
            """UPDATE clientes
               SET nombre = ?, telefono = ?, dni = ?, direccion = ?,
                   notas = ?, limite = ?, saldo_inicial = ?
               WHERE id = ?""",
            (nombre, telefono, dni, direccion, notas, limite, saldo_inicial,
             cliente_id)
        )
        self.connection.commit()

    def set_cliente_activo(self, cliente_id: int, activo: bool) -> None:
        self.cursor.execute(
            "UPDATE clientes SET activo = ? WHERE id = ?",
            (1 if activo else 0, cliente_id))
        self.connection.commit()

    def delete_cliente(self, cliente_id: int) -> bool:
        """Borra un cliente solo si nunca tuvo movimientos; si tiene
        historial hay que desactivarlo (set_cliente_activo)."""
        usado = self.execute_query(
            """SELECT (SELECT COUNT(*) FROM sales WHERE cliente_id = ?) +
                      (SELECT COUNT(*) FROM pagos_cliente WHERE cliente_id = ?) +
                      (SELECT COUNT(*) FROM ajustes_cliente WHERE cliente_id = ?) +
                      (SELECT COUNT(*) FROM clientes
                       WHERE id = ? AND saldo_inicial > 0)
               AS n""", (cliente_id, cliente_id, cliente_id, cliente_id))
        if usado and int(usado[0]['n']) > 0:
            return False
        self.cursor.execute("DELETE FROM clientes WHERE id = ?", (cliente_id,))
        self.connection.commit()
        return True

    def get_clientes(self, texto: str = '', solo_con_deuda: bool = False,
                     incluir_inactivos: bool = False) -> list:
        """Lista de clientes (dict) con `total_fiado`, `total_pagado` y
        `saldo` (lo que deben). `texto` filtra por nombre, teléfono o DNI.
        Los que más deben primero, después por nombre."""
        condiciones = []
        params = []
        if not incluir_inactivos:
            condiciones.append("c.activo = 1")
        texto = _normalizar((texto or '').strip())
        if texto:
            condiciones.append(
                "(norm(c.nombre) LIKE ? OR norm(c.telefono) LIKE ? "
                "OR norm(c.dni) LIKE ?)")
            like = f"%{texto}%"
            params += [like, like, like]
        where = ("WHERE " + " AND ".join(condiciones)) if condiciones else ""
        rows = self.execute_query(
            f"""SELECT c.*,
                  c.saldo_inicial + COALESCE((
                            SELECT SUM({self._FIADO_DE_VENTA})
                            FROM sales s
                            WHERE s.cliente_id = c.id AND s.status = 'active'),
                           0) AS total_fiado,
                  COALESCE((SELECT SUM(p.monto) FROM pagos_cliente p
                            WHERE p.cliente_id = c.id), 0) AS total_pagado,
                  COALESCE((SELECT SUM(a.monto) FROM ajustes_cliente a
                            WHERE a.cliente_id = c.id AND a.anulado = 0),
                           0) AS total_ajustes,
                  (SELECT MAX(p.fecha) FROM pagos_cliente p
                   WHERE p.cliente_id = c.id) AS ultimo_pago,
                  (SELECT MIN(s.date) FROM sales s
                   WHERE s.cliente_id = c.id AND s.status = 'active'
                     AND {self._FIADO_DE_VENTA} > 0) AS primera_deuda
                FROM clientes c {where}""", tuple(params))
        hoy = datetime.now().date()
        ciclos = self._ciclos_actuales()
        for r in rows:
            r.update(ciclos.get(r['id']) or {
                'ciclo_fiado': 0.0, 'ciclo_pagado': 0.0,
                'ciclo_ajustes': 0.0, 'saldada_desde': None})
            r['total_fiado'] = round(float(r['total_fiado']), 2)
            r['total_pagado'] = round(float(r['total_pagado']), 2)
            r['total_ajustes'] = round(float(r['total_ajustes']), 2)
            r['saldo'] = round(r['total_fiado'] + r['total_ajustes']
                               - r['total_pagado'], 2)
            r['dias_sin_pagar'] = self._dias_sin_pagar(r, hoy)
        if solo_con_deuda:
            rows = [r for r in rows if r['saldo'] > 0.005]
        rows.sort(key=lambda r: (-r['saldo'], r['nombre'].lower()))
        return rows

    def _ciclos_actuales(self) -> dict:
        """Por cada cliente, lo fiado, pagado y ajustado DESDE la última
        vez que su cuenta quedó saldada (en 0 o a favor): así el "total
        fiado" que se ve arranca de cero cuando termina de pagar todo, y el
        histórico completo sigue en total_fiado / total_pagado. Devuelve
        {cliente_id: {ciclo_fiado, ciclo_pagado, ciclo_ajustes,
        saldada_desde}}; `saldada_desde` es la fecha en que se saldó (None
        si nunca estuvo saldada)."""
        eventos = {}

        def agregar(cid, fecha, tipo, monto):
            eventos.setdefault(cid, []).append((str(fecha), tipo, monto))

        for c in self.execute_query(
                "SELECT id, saldo_inicial FROM clientes "
                "WHERE saldo_inicial <> 0"):
            agregar(c['id'], '0000-00-00 00:00:00', 'fiado',
                    float(c['saldo_inicial']))
        for v in self.execute_query(
                f"""SELECT s.cliente_id AS cid, s.date AS fecha,
                          {self._FIADO_DE_VENTA} AS monto
                   FROM sales s
                   WHERE s.cliente_id IS NOT NULL AND s.status = 'active'
                     AND {self._FIADO_DE_VENTA} > 0"""):
            agregar(v['cid'], v['fecha'], 'fiado', float(v['monto']))
        for p in self.execute_query(
                "SELECT cliente_id AS cid, fecha, monto FROM pagos_cliente"):
            agregar(p['cid'], p['fecha'], 'pago', float(p['monto']))
        for a in self.execute_query(
                "SELECT cliente_id AS cid, fecha, monto FROM ajustes_cliente "
                "WHERE anulado = 0"):
            agregar(a['cid'], a['fecha'], 'ajuste', float(a['monto']))

        resultado = {}
        for cid, lista in eventos.items():
            lista.sort(key=lambda e: e[0])
            corrido = 0.0
            corte = 0
            saldada = None
            base = 0.0
            for i, (fecha, tipo, monto) in enumerate(lista):
                corrido += -monto if tipo == 'pago' else monto
                if corrido <= 0.005:
                    corte, saldada, base = i + 1, fecha, corrido
            fiado = pagado = ajustes = 0.0
            for fecha, tipo, monto in lista[corte:]:
                if tipo == 'fiado':
                    fiado += monto
                elif tipo == 'pago':
                    pagado += monto
                else:
                    ajustes += monto
            if corte and base < -0.005:        # había quedado saldo a favor
                pagado += -base
            resultado[cid] = {
                'ciclo_fiado': round(fiado, 2),
                'ciclo_pagado': round(pagado, 2),
                'ciclo_ajustes': round(ajustes, 2),
                'saldada_desde': (None if saldada is None or
                                  saldada.startswith('0000') else saldada)}
        return resultado

    @staticmethod
    def _dias_sin_pagar(cliente: dict, hoy) -> 'int | None':
        """Días desde el último pago del cliente (o, si nunca pagó, desde
        su primera compra fiada o desde que se lo cargó en la app). None si
        no debe nada."""
        if cliente['saldo'] <= 0.005:
            return None
        desde = (cliente.get('ultimo_pago') or cliente.get('primera_deuda')
                 or cliente.get('created_at'))
        if not desde:
            return None
        try:
            fecha = datetime.strptime(str(desde)[:10], '%Y-%m-%d').date()
        except ValueError:
            return None
        return max((hoy - fecha).days, 0)

    def add_ajuste_cliente(self, cliente_id: int, monto: float,
                           motivo: str) -> int:
        """Ajusta la deuda de un cliente sin inventar una venta ni un
        pago: `monto` positivo la sube, negativo la baja. Queda registrado
        con su motivo y no toca la Caja."""
        self.cursor.execute(
            """INSERT INTO ajustes_cliente (cliente_id, monto, motivo, fecha)
               VALUES (?, ?, ?, ?)""",
            (cliente_id, monto, motivo.strip(),
             datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        self.connection.commit()
        return self.cursor.lastrowid

    def anular_ajuste_cliente(self, ajuste_id: int) -> bool:
        """Deja sin efecto un ajuste (queda en el historial como anulado)."""
        self.cursor.execute(
            """UPDATE ajustes_cliente SET anulado = 1, anulado_fecha = ?
               WHERE id = ? AND anulado = 0""",
            (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), ajuste_id))
        self.connection.commit()
        return self.cursor.rowcount > 0

    def get_ajustes_cliente(self, cliente_id: int) -> list:
        return self.execute_query(
            "SELECT * FROM ajustes_cliente WHERE cliente_id = ? "
            "ORDER BY fecha DESC, id DESC", (cliente_id,))

    def get_cliente(self, cliente_id: int):
        """Un cliente (dict, con su saldo) o None."""
        for c in self.get_clientes(incluir_inactivos=True):
            if c['id'] == cliente_id:
                return c
        return None

    def get_ventas_fiadas_cliente(self, cliente_id: int) -> list:
        """Ventas con parte fiada del cliente (incluye las anuladas, con su
        `status`, para que se vea qué pasó), la más reciente primero. Cada
        una trae `fiado` (lo que quedó sin cobrar), `total` y `productos`
        (texto con el detalle)."""
        ventas = self.execute_query(
            f"""SELECT s.id, s.date, s.total, s.status,
                       {self._FIADO_DE_VENTA} AS fiado
                FROM sales s
                WHERE s.cliente_id = ?
                ORDER BY s.date DESC, s.id DESC""", (cliente_id,))
        for v in ventas:
            detalle = self.execute_query(
                """SELECT p.name, sd.quantity, p.unidad
                   FROM sale_details sd JOIN products p ON p.id = sd.product_id
                   WHERE sd.sale_id = ?""", (v['id'],))
            v['productos'] = ", ".join(
                f"{texto_cantidad(d['quantity'], d['unidad'])} x {d['name']}"
                for d in detalle)
        return ventas

    def get_pagos_cliente(self, cliente_id: int) -> list:
        return self.execute_query(
            "SELECT * FROM pagos_cliente WHERE cliente_id = ? "
            "ORDER BY fecha DESC, id DESC", (cliente_id,))

    def _get_or_create_caja_sesion_hoy(self) -> dict:
        """Sesión de caja de hoy; si todavía no se abrió, la crea con el
        mismo fondo inicial que CajaController (lo contado al cerrar el
        día anterior, o $0)."""
        hoy = datetime.now().strftime('%Y-%m-%d')
        sesion = self.get_caja_sesion_by_fecha(hoy)
        if sesion is None:
            anterior = self.get_last_caja_sesion()
            fondo = 0.0
            if anterior and anterior['efectivo_contado'] is not None:
                fondo = float(anterior['efectivo_contado'])
            self.create_caja_sesion(hoy, fondo)
            sesion = self.get_caja_sesion_by_fecha(hoy)
        return sesion

    def add_pago_cliente(self, cliente_id: int, monto: float,
                         forma_pago: str = 'efectivo', nota: str = '') -> bool:
        """Registra un pago (total o parcial) de un cliente y, si la caja
        de hoy sigue abierta, lo anota como 'Cobro (fiado)' para que entre
        en la plata del día. Devuelve True si quedó anotado en Caja; False
        si la caja de hoy ya estaba cerrada (el pago igual baja la deuda
        del cliente)."""
        cliente = self.get_cliente(cliente_id)
        nombre = cliente['nombre'] if cliente else 'cliente'
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        sesion = self._get_or_create_caja_sesion_hoy()
        movimiento_id = None
        if not sesion['cerrada']:
            self.cursor.execute(
                """INSERT INTO caja_movimientos
                   (sesion_id, tipo, descripcion, monto, fecha, forma_pago)
                   VALUES (?, 'cobro', ?, ?, ?, ?)""",
                (sesion['id'], f"Cobro de fiado - {nombre}", monto, now,
                 forma_pago))
            movimiento_id = self.cursor.lastrowid
        self.cursor.execute(
            """INSERT INTO pagos_cliente
               (cliente_id, monto, forma_pago, fecha, nota, movimiento_id)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (cliente_id, monto, forma_pago, now, nota, movimiento_id))
        self.connection.commit()
        return movimiento_id is not None

    def delete_pago_cliente(self, pago_id: int) -> bool:
        """Anula un pago cargado por error (la deuda vuelve a subir y, si
        estaba en Caja, se saca de ahí). Si ese cobro quedó en una caja ya
        cerrada no se puede borrar: devuelve False."""
        pago = self.execute_query(
            "SELECT * FROM pagos_cliente WHERE id = ?", (pago_id,))
        if not pago:
            return False
        movimiento_id = pago[0]['movimiento_id']
        if movimiento_id is not None:
            cerrada = self.execute_query(
                """SELECT cs.cerrada FROM caja_movimientos cm
                   JOIN caja_sesiones cs ON cs.id = cm.sesion_id
                   WHERE cm.id = ?""", (movimiento_id,))
            if cerrada and cerrada[0]['cerrada']:
                return False
            self.cursor.execute(
                "DELETE FROM caja_movimientos WHERE id = ?", (movimiento_id,))
        self.cursor.execute(
            "DELETE FROM pagos_cliente WHERE id = ?", (pago_id,))
        self.connection.commit()
        return True

    # ===== Resumen por período =====

    def get_resumen_periodo(self, desde: str, hasta: str) -> dict:
        """Cálculo general de los días entre `desde` y `hasta` (YYYY-MM-DD,
        ambos incluidos), con la misma lógica que Caja: lo vendido no cuenta
        el fiado sin cobrar y suma lo cobrado de fiados; el resultado es
        vendido menos gastos. Los gastos incluyen lo que pagó el dueño de
        su bolsillo (sale en `bolsillo`, ya incluido en `gastos`); los
        retiros del dueño no son gastos.

        Devuelve {'dias': [...], 'totales': {...}, 'productos': [...]}, con
        todos los días del rango (también los que no tuvieron movimiento)."""
        from datetime import date, timedelta

        d1 = date.fromisoformat(desde)
        d2 = date.fromisoformat(hasta)
        dias = {}
        d = d1
        while d <= d2:
            dias[d.isoformat()] = {
                'fecha': d.isoformat(), 'efectivo': 0.0,
                'transferencia': 0.0, 'posnet': 0.0, 'fiado': 0.0,
                'cobros': 0.0, 'gastos': 0.0, 'bolsillo': 0.0,
                'retiros': 0.0,
                'ventas': 0, 'total_ventas': 0.0}
            d += timedelta(days=1)
        rango = (desde, hasta)

        # Ventas de un solo método (las 'mixto' se reparten abajo)
        for r in self.execute_query(
                """SELECT substr(date, 1, 10) AS dia, payment_method,
                          SUM(total) AS total
                   FROM sales
                   WHERE status = 'active' AND payment_method != 'mixto'
                     AND substr(date, 1, 10) BETWEEN ? AND ?
                   GROUP BY dia, payment_method""", rango):
            if r['dia'] in dias and r['payment_method'] in dias[r['dia']]:
                dias[r['dia']][r['payment_method']] += float(r['total'])
        for r in self.execute_query(
                """SELECT substr(s.date, 1, 10) AS dia, sp.payment_method,
                          SUM(sp.amount) AS total
                   FROM sale_payments sp JOIN sales s ON s.id = sp.sale_id
                   WHERE s.status = 'active'
                     AND substr(s.date, 1, 10) BETWEEN ? AND ?
                   GROUP BY dia, sp.payment_method""", rango):
            if r['dia'] in dias and r['payment_method'] in dias[r['dia']]:
                dias[r['dia']][r['payment_method']] += float(r['total'])

        # Cantidad y monto total de las ventas (incluye las fiadas)
        for r in self.execute_query(
                """SELECT substr(date, 1, 10) AS dia, COUNT(*) AS n,
                          SUM(total) AS total
                   FROM sales
                   WHERE status = 'active'
                     AND substr(date, 1, 10) BETWEEN ? AND ?
                   GROUP BY dia""", rango):
            if r['dia'] in dias:
                dias[r['dia']]['ventas'] = int(r['n'])
                dias[r['dia']]['total_ventas'] = float(r['total'])

        # Movimientos de Caja: cobros de fiado, gastos y retiros
        for r in self.execute_query(
                """SELECT cs.fecha AS dia, cm.tipo, SUM(cm.monto) AS total
                   FROM caja_movimientos cm
                   JOIN caja_sesiones cs ON cs.id = cm.sesion_id
                   WHERE cm.tipo IN ('cobro', 'gasto', 'retiro', 'bolsillo')
                     AND cs.fecha BETWEEN ? AND ?
                   GROUP BY cs.fecha, cm.tipo""", rango):
            if r['dia'] not in dias:
                continue
            if r['tipo'] == 'bolsillo':
                # gasto pagado por el dueño: cuenta como gasto del negocio
                dias[r['dia']]['bolsillo'] += float(r['total'])
                dias[r['dia']]['gastos'] += float(r['total'])
            else:
                clave = {'cobro': 'cobros', 'gasto': 'gastos',
                         'retiro': 'retiros'}[r['tipo']]
                dias[r['dia']][clave] += float(r['total'])

        lista = []
        for dia in sorted(dias):
            x = dias[dia]
            x['vendido'] = (x['efectivo'] + x['transferencia'] + x['posnet']
                            + x['cobros'])
            x['resultado'] = x['vendido'] - x['gastos']
            lista.append(x)

        claves = ('efectivo', 'transferencia', 'posnet', 'fiado', 'cobros',
                  'gastos', 'bolsillo', 'retiros', 'ventas', 'total_ventas', 'vendido',
                  'resultado')
        totales = {k: sum(x[k] for x in lista) for k in claves}
        totales['ticket_promedio'] = (
            totales['total_ventas'] / totales['ventas']
            if totales['ventas'] else 0.0)
        totales['dias'] = len(lista)
        totales['fiado_pendiente'] = sum(
            c['saldo'] for c in self.get_clientes() if c['saldo'] > 0.005)

        productos = self.execute_query(
            """SELECT p.name AS producto, SUM(sd.quantity) AS cantidad,
                      SUM(sd.quantity * sd.unit_price) AS monto
               FROM sale_details sd
               JOIN products p ON p.id = sd.product_id
               JOIN sales s ON s.id = sd.sale_id
               WHERE s.status = 'active' AND p.barcode NOT LIKE 'VAR%'
                 AND substr(s.date, 1, 10) BETWEEN ? AND ?
               GROUP BY p.id, p.name
               ORDER BY cantidad DESC, monto DESC
               LIMIT 100""", rango)
        # Lo vendido como "Varios" (sin producto cargado) no se puede
        # ranquear: se informa aparte, con su peso en el total vendido.
        detalle = self.execute_query(
            """SELECT
                 COALESCE(SUM(sd.quantity * sd.unit_price), 0) AS total,
                 COALESCE(SUM(CASE WHEN p.barcode LIKE 'VAR%'
                              THEN sd.quantity * sd.unit_price END), 0) AS varios
               FROM sale_details sd
               JOIN products p ON p.id = sd.product_id
               JOIN sales s ON s.id = sd.sale_id
               WHERE s.status = 'active'
                 AND substr(s.date, 1, 10) BETWEEN ? AND ?""", rango)[0]
        return {'dias': lista, 'totales': totales, 'productos': productos,
                'detalle_total': float(detalle['total']),
                'varios': float(detalle['varios'])}

    @staticmethod
    def _mes_atras(d):
        """La misma fecha un mes antes (si ese mes no tiene ese día, el
        último: 31/03 -> 28/02)."""
        from datetime import date
        mes = d.month - 1 or 12
        anio = d.year - (1 if d.month == 1 else 0)
        return date(anio, mes, min(d.day, calendar.monthrange(anio, mes)[1]))

    def get_analisis_periodo(self, desde: str, hasta: str,
                             comparar: str = 'anterior') -> dict:
        """Datos para decidir: el período elegido, otro período con el que
        compararlo, el promedio por día de la semana (por hora abierta) y
        las horas del día en que más y menos se vende.

        `comparar`: 'anterior' (los mismos días de largo justo antes),
        'mes_anterior' (el mismo tramo del mes anterior) o
        'semana_anterior' (el mismo tramo una semana antes). Si el período
        de comparación empieza antes de que hubiera datos, viene
        `anterior_completo` en False (la comparación no es confiable)."""
        from datetime import date, timedelta
        actual = self.get_resumen_periodo(desde, hasta)
        d1, d2 = date.fromisoformat(desde), date.fromisoformat(hasta)
        n = (d2 - d1).days + 1
        if comparar == 'semana_anterior':
            ant_desde, ant_hasta = d1 - timedelta(days=7), d2 - timedelta(days=7)
        elif comparar == 'mes_anterior':
            ant_desde, ant_hasta = self._mes_atras(d1), self._mes_atras(d2)
        else:
            ant_hasta = d1 - timedelta(days=1)
            ant_desde = ant_hasta - timedelta(days=n - 1)
        anterior = self.get_resumen_periodo(
            ant_desde.isoformat(), ant_hasta.isoformat())['totales']
        primer = self.execute_query(
            "SELECT MIN(substr(date, 1, 10)) AS d FROM sales "
            "WHERE status = 'active'")[0]['d']
        anterior_completo = bool(primer) and ant_desde.isoformat() >= primer

        # Ventas por día y por hora (para saber cuándo estuvo abierto el
        # local: de la primera a la última venta de cada día)
        filas = self.execute_query(
            """SELECT substr(date, 1, 10) AS dia,
                      CAST(substr(date, 12, 2) AS INTEGER) AS hora,
                      COUNT(*) AS n, SUM(total) AS t
               FROM sales
               WHERE status = 'active'
                 AND substr(date, 1, 10) BETWEEN ? AND ?
               GROUP BY dia, hora""", (desde, hasta))
        rango = {}
        for f in filas:
            lo, hi = rango.get(f['dia'], (f['hora'], f['hora']))
            rango[f['dia']] = (min(lo, f['hora']), max(hi, f['hora']))

        semana = {i: {'dias': 0, 'ventas': 0, 'total': 0.0, 'horas': 0,
                      'dias_con_ventas': 0} for i in range(7)}
        for d in actual['dias']:
            w = date.fromisoformat(d['fecha']).weekday()
            semana[w]['dias'] += 1
            semana[w]['ventas'] += d['ventas']
            semana[w]['total'] += d['total_ventas']
            if d['fecha'] in rango:
                lo, hi = rango[d['fecha']]
                semana[w]['horas'] += hi - lo + 1
                semana[w]['dias_con_ventas'] += 1

        # Cada hora se promedia solo entre los días en que el local estaba
        # abierto a esa hora (así un domingo cerrado a la tarde no cuenta
        # como "tarde floja").
        por_hora = {}
        for f in filas:
            h = por_hora.setdefault(f['hora'], {
                'hora': f['hora'], 'ventas': 0, 'total': 0.0,
                'dias_abierto': 0})
            h['ventas'] += int(f['n'])
            h['total'] += float(f['t'])
        for h in por_hora.values():
            h['dias_abierto'] = sum(
                1 for lo, hi in rango.values() if lo <= h['hora'] <= hi)
        for hora in range(24):               # horas abiertas sin ninguna venta
            dias_ab = sum(1 for lo, hi in rango.values() if lo <= hora <= hi)
            if hora not in por_hora and dias_ab:
                por_hora[hora] = {'hora': hora, 'ventas': 0, 'total': 0.0,
                                  'dias_abierto': dias_ab}
        horas = []
        for h in por_hora.values():
            dias_ab = max(h['dias_abierto'], 1)
            h['promedio'] = h['total'] / dias_ab
            h['ventas_por_dia'] = h['ventas'] / dias_ab
            horas.append(h)
        horas.sort(key=lambda h: -h['promedio'])
        return {'actual': actual, 'anterior': anterior, 'semana': semana,
                'horas': horas, 'dias': n,
                'comparar': comparar,
                'anterior_desde': ant_desde.isoformat(),
                'anterior_hasta': ant_hasta.isoformat(),
                'anterior_completo': anterior_completo}

    # ===== Carteles de precio =====

    def get_nombres_cartel(self) -> dict:
        """{id de producto: nombre elegido para el cartel}. Es el nombre que
        se imprime en el estante (más legible que el del inventario)."""
        return {r['product_id']: r['nombre'] for r in self.execute_query(
            "SELECT product_id, nombre FROM nombres_cartel")}

    def set_nombre_cartel(self, product_id: int, nombre: str) -> None:
        """Guarda el nombre para el cartel de un producto; vacío lo borra
        (vuelve a usarse el nombre automático)."""
        nombre = (nombre or '').strip()
        if not nombre:
            self.cursor.execute(
                "DELETE FROM nombres_cartel WHERE product_id = ?",
                (product_id,))
        else:
            self.cursor.execute(
                "INSERT INTO nombres_cartel (product_id, nombre) VALUES (?, ?) "
                "ON CONFLICT(product_id) DO UPDATE SET nombre = excluded.nombre",
                (product_id, nombre))
        self.connection.commit()

    # ===== Grupos de productos y su estadística =====

    def get_grupos(self) -> list:
        return self.execute_query(
            """SELECT g.id, g.nombre,
                      (SELECT COUNT(*) FROM grupo_producto_items i
                       WHERE i.grupo_id = g.id) AS productos
               FROM grupos_producto g ORDER BY g.nombre COLLATE NOCASE""")

    def add_grupo(self, nombre: str) -> int:
        """Crea un grupo (el nombre no se puede repetir)."""
        nombre = " ".join((nombre or '').split())
        if not nombre:
            raise ValueError("El grupo necesita un nombre")
        self.cursor.execute(
            "INSERT INTO grupos_producto (nombre) VALUES (?)", (nombre,))
        self.connection.commit()
        return self.cursor.lastrowid

    def delete_grupo(self, grupo_id: int) -> None:
        self.cursor.execute(
            "DELETE FROM grupo_producto_items WHERE grupo_id = ?", (grupo_id,))
        self.cursor.execute(
            "DELETE FROM grupos_producto WHERE id = ?", (grupo_id,))
        self.connection.commit()

    def get_productos_grupo(self, grupo_id: int) -> list:
        return self.execute_query(
            """SELECT p.id, p.barcode, p.name, p.price, p.unidad
               FROM grupo_producto_items i JOIN products p ON p.id = i.product_id
               WHERE i.grupo_id = ? ORDER BY p.name""", (grupo_id,))

    def set_productos_grupo(self, grupo_id: int, product_ids: list) -> None:
        """Deja el grupo con exactamente esos productos."""
        self.cursor.execute(
            "DELETE FROM grupo_producto_items WHERE grupo_id = ?", (grupo_id,))
        for pid in dict.fromkeys(product_ids):
            self.cursor.execute(
                "INSERT INTO grupo_producto_items (grupo_id, product_id) "
                "VALUES (?, ?)", (grupo_id, pid))
        self.connection.commit()

    # ===== Atajos de productos (número corto = código de barras) =====

    @staticmethod
    def normalizar_atajo(texto: str):
        """'007' -> '7'. None si no es un número de 1 a 6 cifras (mayor que
        0): así nunca se confunde con un código de barras real."""
        t = (texto or '').strip()
        if not t.isdigit() or len(t) > 6 or int(t) == 0:
            return None
        return str(int(t))

    def get_atajos(self) -> list:
        """Atajos con su producto, ordenados por número (los productos
        archivados no figuran)."""
        return self.execute_query(
            """SELECT a.codigo, p.id, p.barcode, p.name, p.price, p.unidad
               FROM atajos_codigos a JOIN products p ON p.id = a.product_id
               WHERE p.archivado = 0
               ORDER BY CAST(a.codigo AS INTEGER)""")

    def set_atajos(self, pares: list) -> None:
        """Deja los atajos exactamente con estos pares (número, id de
        producto). Los números no se pueden repetir ni coincidir con el
        código de barras de un producto."""
        vistos = {}
        for codigo, pid in pares:
            c = self.normalizar_atajo(str(codigo))
            if c is None:
                raise ValueError(
                    f"«{codigo}» no sirve: usá un número de 1 a 6 cifras.")
            if c in vistos:
                raise ValueError(f"El número {c} está repetido.")
            if self.execute_query(
                    "SELECT 1 FROM products WHERE barcode = ?", (c,)):
                raise ValueError(
                    f"El número {c} ya es el código de barras de un "
                    "producto: elegí otro.")
            vistos[c] = int(pid)
        self.cursor.execute("DELETE FROM atajos_codigos")
        for c, pid in vistos.items():
            self.cursor.execute(
                "INSERT INTO atajos_codigos (codigo, product_id) VALUES (?, ?)",
                (c, pid))
        self.connection.commit()

    def get_barcode_por_atajo(self, texto: str):
        """Código de barras del producto asignado a ese número, o None."""
        c = self.normalizar_atajo(texto)
        if c is None:
            return None
        r = self.execute_query(
            """SELECT p.barcode FROM atajos_codigos a
               JOIN products p ON p.id = a.product_id
               WHERE a.codigo = ? AND p.archivado = 0""", (c,))
        return r[0]['barcode'] if r else None

    def get_mas_vendidos(self, limite: int = 12, dias: int = 90) -> list:
        """Los productos que más veces se vendieron en los últimos `dias`
        días (sin los artículos 'Varios'), el más vendido primero."""
        desde = (datetime.now() - timedelta(days=dias)).strftime('%Y-%m-%d')
        return self.execute_query(
            """SELECT p.id, p.barcode, p.name, p.price, p.stock, p.unidad
               FROM sale_details sd
               JOIN sales s ON s.id = sd.sale_id
               JOIN products p ON p.id = sd.product_id
               WHERE s.status = 'active' AND substr(s.date, 1, 10) >= ?
                 AND p.barcode NOT LIKE 'VAR%' AND p.archivado = 0
               GROUP BY p.id ORDER BY COUNT(*) DESC, p.name LIMIT ?""",
            (desde, limite))

    def get_ventas_productos(self, product_ids: list, desde: str, hasta: str):
        """Igual que get_ventas_grupo pero para una lista de productos
        (un producto suelto o los de un grupo). Devuelve
        (filas, dias_abiertos, unidad, desglose): `desglose` es lo vendido
        de cada producto en el período, el que más vendió primero."""
        ids = list(dict.fromkeys(int(i) for i in product_ids))
        if not ids:
            return [], [], 'u', []
        marcas = ",".join("?" for _ in ids)
        filas = self.execute_query(
            f"""SELECT substr(s.date, 1, 10) AS dia,
                       SUM(sd.quantity) AS cantidad,
                       SUM(sd.quantity * sd.unit_price) AS monto
                FROM sale_details sd JOIN sales s ON s.id = sd.sale_id
                WHERE sd.product_id IN ({marcas}) AND s.status = 'active'
                  AND substr(s.date, 1, 10) BETWEEN ? AND ?
                GROUP BY dia ORDER BY dia""", (*ids, desde, hasta))
        abiertos = [r['dia'] for r in self.execute_query(
            """SELECT DISTINCT substr(date, 1, 10) AS dia FROM sales
               WHERE status = 'active' AND substr(date, 1, 10) BETWEEN ? AND ?""",
            (desde, hasta))]
        productos = self.execute_query(
            f"SELECT id, name, unidad FROM products WHERE id IN ({marcas})",
            tuple(ids))
        unidades = {p['unidad'] for p in productos}
        unidad = ('kg' if unidades == {'kg'} else
                  'u' if unidades <= {'u'} else 'mixto')
        desglose = self.execute_query(
            f"""SELECT p.id, p.name AS nombre, p.unidad,
                       SUM(sd.quantity) AS cantidad,
                       SUM(sd.quantity * sd.unit_price) AS monto
                FROM sale_details sd
                JOIN sales s ON s.id = sd.sale_id
                JOIN products p ON p.id = sd.product_id
                WHERE sd.product_id IN ({marcas}) AND s.status = 'active'
                  AND substr(s.date, 1, 10) BETWEEN ? AND ?
                GROUP BY p.id ORDER BY cantidad DESC""", (*ids, desde, hasta))
        return filas, abiertos, unidad, desglose

    def get_ventas_productos_por_dia(self, product_ids: list, desde: str,
                                     hasta: str) -> list:
        """Lo vendido de cada producto en cada día (ventas activas):
        [{'dia', 'product_id', 'cantidad'}]. Sirve para dividir cada barra
        del gráfico por producto."""
        ids = list(dict.fromkeys(int(i) for i in product_ids))
        if not ids:
            return []
        marcas = ",".join("?" for _ in ids)
        return self.execute_query(
            f"""SELECT substr(s.date, 1, 10) AS dia, sd.product_id,
                       SUM(sd.quantity) AS cantidad
                FROM sale_details sd JOIN sales s ON s.id = sd.sale_id
                WHERE sd.product_id IN ({marcas}) AND s.status = 'active'
                  AND substr(s.date, 1, 10) BETWEEN ? AND ?
                GROUP BY dia, sd.product_id ORDER BY dia""",
            (*ids, desde, hasta))

    def get_ventas_grupo(self, grupo_id: int, desde: str, hasta: str):
        """Lo vendido de un grupo por día (ventas activas, `desde` y
        `hasta` en YYYY-MM-DD, ambos incluidos) y los días con alguna venta
        de cualquier producto (días en que el local estuvo abierto).
        Devuelve (filas, dias_abiertos, unidad): unidad es 'kg' si todo el
        grupo se vende por kilo, 'u' si es todo por unidad y 'mixto' si hay
        de los dos."""
        filas = self.execute_query(
            """SELECT substr(s.date, 1, 10) AS dia,
                      SUM(sd.quantity) AS cantidad,
                      SUM(sd.quantity * sd.unit_price) AS monto
               FROM sale_details sd
               JOIN sales s ON s.id = sd.sale_id
               JOIN grupo_producto_items g ON g.product_id = sd.product_id
               WHERE g.grupo_id = ? AND s.status = 'active'
                 AND substr(s.date, 1, 10) BETWEEN ? AND ?
               GROUP BY dia ORDER BY dia""", (grupo_id, desde, hasta))
        abiertos = [r['dia'] for r in self.execute_query(
            """SELECT DISTINCT substr(date, 1, 10) AS dia FROM sales
               WHERE status = 'active' AND substr(date, 1, 10) BETWEEN ? AND ?""",
            (desde, hasta))]
        unidades = {r['unidad'] for r in self.execute_query(
            """SELECT DISTINCT p.unidad FROM grupo_producto_items i
               JOIN products p ON p.id = i.product_id WHERE i.grupo_id = ?""",
            (grupo_id,))}
        unidad = ('kg' if unidades == {'kg'} else
                  'u' if unidades <= {'u'} else 'mixto')
        return filas, abiertos, unidad

    def buscar_productos(self, texto: str, limite: int = 200) -> list:
        """Productos cuyo nombre o código contiene el texto (sin importar
        tildes ni mayúsculas); no incluye los artículos 'Varios'. Con varias
        palabras ("pan dulce") tienen que estar todas, en cualquier orden.
        Primero salen los que empiezan con lo escrito."""
        palabras = _normalizar((texto or '').strip()).split()
        if not palabras:                     # sin texto: todos, por nombre
            return self.execute_query(
                """SELECT id, barcode, name, price, stock, unidad
                   FROM products WHERE barcode NOT LIKE 'VAR%'
                     AND archivado = 0 ORDER BY name LIMIT ?""", (limite,))
        condiciones = " AND ".join(
            "(norm(name) LIKE ? OR barcode LIKE ?)" for _ in palabras)
        params = []
        for w in palabras:
            params += [f"%{w}%", f"%{w}%"]
        params += [f"{palabras[0]}%", limite]
        return self.execute_query(
            f"""SELECT id, barcode, name, price, stock, unidad FROM products
                WHERE barcode NOT LIKE 'VAR%' AND archivado = 0
                  AND {condiciones}
                ORDER BY (norm(name) LIKE ?) DESC, name LIMIT ?""",
            tuple(params))

    # ===== Pedidos a proveedores =====

    def get_proveedores(self) -> list:
        return self.execute_query(
            "SELECT * FROM proveedores WHERE activo = 1 ORDER BY nombre")

    def get_or_create_proveedor(self, nombre: str, telefono: str = '') -> int:
        """Id del proveedor con ese nombre (sin distinguir mayúsculas ni
        tildes); si no existe lo crea."""
        buscado = _normalizar(nombre.strip())
        for p in self.execute_query("SELECT id, nombre FROM proveedores"):
            if _normalizar(p['nombre'].strip()) == buscado:
                self.cursor.execute(
                    "UPDATE proveedores SET activo = 1 WHERE id = ?",
                    (p['id'],))
                self.connection.commit()
                return p['id']
        self.cursor.execute(
            "INSERT INTO proveedores (nombre, telefono) VALUES (?, ?)",
            (nombre.strip(), telefono.strip()))
        self.connection.commit()
        return self.cursor.lastrowid

    @staticmethod
    def _sumar_periodo(fecha_iso: str, repetir: str) -> str:
        """Fecha del siguiente vencimiento: una semana después, o el mismo
        día del mes siguiente (si ese mes no tiene ese día, el último)."""
        from datetime import date, timedelta
        d = date.fromisoformat(fecha_iso)
        if repetir == 'semanal':
            return (d + timedelta(days=7)).isoformat()
        mes = d.month % 12 + 1
        anio = d.year + (1 if d.month == 12 else 0)
        dia = min(d.day, calendar.monthrange(anio, mes)[1])
        return date(anio, mes, dia).isoformat()

    def add_pedido(self, proveedor_id: int, fecha_estimada: str,
                   monto_estimado: float, nota: str = '',
                   tipo: str = 'pedido', repetir: str = 'no') -> int:
        """`tipo` es 'pedido' (a un proveedor) o 'servicio' (luz, alquiler,
        impuestos...). `repetir` es 'no', 'semanal' o 'mensual': al marcarlo
        como pagado se crea solo el siguiente."""
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        self.cursor.execute(
            """INSERT INTO pedidos
               (proveedor_id, fecha_estimada, monto_estimado, nota, tipo,
                repetir, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (proveedor_id, fecha_estimada, monto_estimado, nota, tipo,
             repetir, now))
        self.connection.commit()
        return self.cursor.lastrowid

    def update_pedido(self, pedido_id: int, proveedor_id: int,
                      fecha_estimada: str, monto_estimado: float,
                      nota: str, tipo: str = 'pedido',
                      repetir: str = 'no') -> None:
        self.cursor.execute(
            """UPDATE pedidos
               SET proveedor_id = ?, fecha_estimada = ?, monto_estimado = ?,
                   nota = ?, tipo = ?, repetir = ?
               WHERE id = ?""",
            (proveedor_id, fecha_estimada, monto_estimado, nota, tipo,
             repetir, pedido_id))
        self.connection.commit()

    def get_pedido(self, pedido_id: int):
        r = self.execute_query(
            """SELECT p.*, pr.nombre AS proveedor, pr.telefono AS telefono
               FROM pedidos p JOIN proveedores pr ON pr.id = p.proveedor_id
               WHERE p.id = ?""", (pedido_id,))
        return r[0] if r else None

    def get_pedidos(self, estados: list = None) -> list:
        """Pedidos (con el nombre del proveedor), por fecha de llegada.
        `estados` filtra por estado ('pendiente', 'recibido', 'cancelado')."""
        where, params = "", ()
        if estados:
            where = "WHERE p.estado IN (%s)" % ",".join("?" * len(estados))
            params = tuple(estados)
        return self.execute_query(
            f"""SELECT p.*, pr.nombre AS proveedor, pr.telefono AS telefono
                FROM pedidos p JOIN proveedores pr ON pr.id = p.proveedor_id
                {where}
                ORDER BY p.fecha_estimada, p.id""", params)

    def set_pedido_cancelado(self, pedido_id: int) -> None:
        self.cursor.execute(
            "UPDATE pedidos SET estado = 'cancelado' WHERE id = ? "
            "AND estado = 'pendiente'", (pedido_id,))
        self.connection.commit()

    def delete_pedido(self, pedido_id: int) -> bool:
        """Borra un pedido que todavía no se recibió (uno recibido tiene un
        gasto en Caja asociado: primero hay que deshacer la recepción)."""
        pedido = self.get_pedido(pedido_id)
        if not pedido or pedido['estado'] == 'recibido':
            return False
        self.cursor.execute("DELETE FROM pedidos WHERE id = ?", (pedido_id,))
        self.connection.commit()
        return True

    def get_pagos_pedido(self, pedido_id: int) -> list:
        """Las partes con que se pagó un pedido (forma de pago y monto). Los
        pedidos recibidos antes del pago dividido no tienen partes."""
        return self.execute_query(
            "SELECT forma_pago, monto FROM pedidos_pagos WHERE pedido_id = ? "
            "ORDER BY id", (pedido_id,))

    @staticmethod
    def _partes_de_pago(monto_final: float, forma_pago: str, pagos) -> list:
        """Lista [(forma, monto)] del pago. Con `pagos` (pago dividido) las
        partes tienen que sumar el total; sin él, todo va con `forma_pago`."""
        validas = ('efectivo', 'transferencia', 'bolsillo')
        if not pagos:
            if forma_pago not in validas:
                raise ValueError(f"Forma de pago inválida: {forma_pago}")
            return [(forma_pago, float(monto_final))]
        partes = []
        for forma, monto in pagos:
            if forma not in validas:
                raise ValueError(f"Forma de pago inválida: {forma}")
            if float(monto) < 0:
                raise ValueError("Los montos no pueden ser negativos")
            if float(monto) > 0:
                partes.append((forma, float(monto)))
        if not partes or abs(sum(m for _, m in partes) - monto_final) > 0.01:
            raise ValueError("Las partes del pago no suman el total")
        return partes

    def recibir_pedido(self, pedido_id: int, monto_final: float,
                       forma_pago: str, pagos=None):
        """Confirma que llegó un pedido: guarda lo realmente pagado y cómo,
        y lo anota como gasto en la Caja de hoy (si sigue abierta).
        Devuelve True si quedó anotado en Caja, False si la caja de hoy ya
        estaba cerrada (el pedido igual queda recibido), o None si el
        pedido no se puede recibir (ya recibido o cancelado).

        `forma_pago` puede ser 'efectivo', 'transferencia' o 'bolsillo' (lo
        pagó el dueño de su bolsillo): en ese caso en Caja queda como
        "pago de bolsillo", que SÍ cuenta como gasto del negocio pero no
        mueve el efectivo del cajón (la plata la puso el dueño).

        Para pagar una parte de cada forma (ej. 20.000 en efectivo y el
        resto por transferencia) se pasa `pagos`, una lista de
        (forma, monto) que suma `monto_final`: cada parte queda como su
        propio movimiento en Caja y el pedido figura como 'mixto'."""
        pedido = self.get_pedido(pedido_id)
        if not pedido or pedido['estado'] != 'pendiente':
            return None
        partes = self._partes_de_pago(monto_final, forma_pago, pagos)
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        sesion = self._get_or_create_caja_sesion_hoy()
        abierta = not sesion['cerrada']
        descripcion = (f"{'Pago' if pedido['tipo'] == 'servicio' else 'Pedido'}"
                       f" - {pedido['proveedor']}")
        primer_movimiento = None
        for forma, monto in partes:
            movimiento_id = None
            if abierta:
                de_bolsillo = forma == 'bolsillo'
                self.cursor.execute(
                    """INSERT INTO caja_movimientos
                       (sesion_id, tipo, descripcion, monto, fecha, forma_pago)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (sesion['id'], 'bolsillo' if de_bolsillo else 'gasto',
                     descripcion, monto, now,
                     'efectivo' if de_bolsillo else forma))
                movimiento_id = self.cursor.lastrowid
                if primer_movimiento is None:
                    primer_movimiento = movimiento_id
            self.cursor.execute(
                """INSERT INTO pedidos_pagos
                   (pedido_id, forma_pago, monto, movimiento_id)
                   VALUES (?, ?, ?, ?)""",
                (pedido_id, forma, monto, movimiento_id))
        forma_guardada = partes[0][0] if len(partes) == 1 else 'mixto'
        self.cursor.execute(
            """UPDATE pedidos
               SET estado = 'recibido', monto_final = ?, forma_pago = ?,
                   fecha_recibido = ?, movimiento_id = ?
               WHERE id = ?""",
            (monto_final, forma_guardada, now, primer_movimiento, pedido_id))
        # Si se repite (ej. la luz todos los meses), queda cargado el
        # siguiente, con lo que se pagó esta vez como monto aproximado.
        if pedido['repetir'] in ('semanal', 'mensual'):
            siguiente = self.add_pedido(
                pedido['proveedor_id'],
                self._sumar_periodo(pedido['fecha_estimada'],
                                    pedido['repetir']),
                monto_final, pedido['nota'], pedido['tipo'],
                pedido['repetir'])
            self.cursor.execute(
                "UPDATE pedidos SET siguiente_id = ? WHERE id = ?",
                (siguiente, pedido_id))
        self.connection.commit()
        return abierta

    def deshacer_recepcion(self, pedido_id: int) -> bool:
        """Vuelve un pedido recibido a pendiente (por si se confirmó por
        error) y saca sus gastos de Caja (uno por cada parte del pago). Si
        alguno quedó en una caja ya cerrada no se puede deshacer: devuelve
        False y no cambia nada."""
        pedido = self.get_pedido(pedido_id)
        if not pedido or pedido['estado'] != 'recibido':
            return False
        movimientos = {r['movimiento_id'] for r in self.execute_query(
            "SELECT movimiento_id FROM pedidos_pagos WHERE pedido_id = ? "
            "AND movimiento_id IS NOT NULL", (pedido_id,))}
        if pedido['movimiento_id'] is not None:       # pedidos viejos
            movimientos.add(pedido['movimiento_id'])
        for mid in movimientos:
            cerrada = self.execute_query(
                """SELECT cs.cerrada FROM caja_movimientos cm
                   JOIN caja_sesiones cs ON cs.id = cm.sesion_id
                   WHERE cm.id = ?""", (mid,))
            if cerrada and cerrada[0]['cerrada']:
                return False
        for mid in movimientos:
            self.cursor.execute(
                "DELETE FROM caja_movimientos WHERE id = ?", (mid,))
        self.cursor.execute(
            "DELETE FROM pedidos_pagos WHERE pedido_id = ?", (pedido_id,))
        # El siguiente que se había creado solo se saca (si sigue pendiente)
        if pedido['siguiente_id']:
            self.cursor.execute(
                "DELETE FROM pedidos WHERE id = ? AND estado = 'pendiente'",
                (pedido['siguiente_id'],))
        self.cursor.execute(
            """UPDATE pedidos
               SET estado = 'pendiente', monto_final = NULL,
                   forma_pago = NULL, fecha_recibido = NULL,
                   movimiento_id = NULL, siguiente_id = NULL
               WHERE id = ?""", (pedido_id,))
        self.connection.commit()
        return True

    def __del__(self):
        # No cerrar la conexión en el destructor ya que es compartida
        pass
