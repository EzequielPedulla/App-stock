"""Controlador para el módulo de reportes."""

from typing import Any
from tkinter import messagebox
from ..services import ticket_opciones
import os

from ..models.database import Database
from ..services.export_service import ExportService


_ETIQUETAS_METODO = {
    'efectivo': 'Efectivo', 'transferencia': 'Transferencia',
    'posnet': 'Posnet', 'fiado': 'Fiado', 'mixto': 'Mixto'}

class ReportController:
    """Controlador para gestionar reportes y exportaciones."""

    def __init__(self, report_form: Any, product_list: Any = None) -> None:
        """
        Inicializa el controlador de reportes.

        Args:
            report_form: Formulario de reportes (vista)
            product_list: Lista de productos para refrescar después de anular ventas
        """
        self.report_form = report_form
        self.product_list = product_list
        self.db = Database()
        self.export_service = ExportService()
        # Establecer la referencia del controlador en la vista
        self.report_form.report_controller = self
        self.refresh()
        self._connect_events()

    def _connect_events(self) -> None:
        """Conecta los eventos de la vista."""
        self.report_form.tabla_ventas.bind(
            '<Double-1>', self._on_sale_double_click)

    def refresh(self) -> None:
        """Actualiza todos los datos de los reportes."""
        ultimas = self._get_ultimas_ventas()

        self.report_form.update_data(ultimas_ventas=ultimas)
        self.report_form.update_idletasks()

    def get_analisis_periodo(self, desde: str, hasta: str,
                             comparar: str = 'anterior') -> dict:
        """Período elegido + período de comparación + días de la semana +
        horas."""
        return self.db.get_analisis_periodo(desde, hasta, comparar)

    def get_resumen_periodo(self, desde: str, hasta: str) -> dict:
        """Cálculo general entre dos fechas (ver Database.get_resumen_periodo)."""
        return self.db.get_resumen_periodo(desde, hasta)

    def export_period_summary_to_excel(self, desde: str, hasta: str,
                                       top: int = 20) -> None:
        """Exporta a Excel el resumen del período elegido, con los `top`
        productos más vendidos."""
        try:
            resumen = self.db.get_resumen_periodo(desde, hasta)
            resumen['productos'] = resumen['productos'][:top]
            filename = self.export_service.export_period_summary_to_excel(
                desde, hasta, resumen)
            if messagebox.askyesno(
                "Exportación exitosa",
                f"Archivo generado:\n{filename}\n\n¿Desea abrirlo?"
            ):
                os.startfile(filename)
        except Exception as e:
            messagebox.showerror(
                "Error al exportar", f"No se pudo exportar a Excel:\n{str(e)}")

    def get_resumen_dia(self, fecha: str) -> dict:
        """Total vendido y cantidad de ventas de un día, con la misma
        lógica que Caja: el total vendido no cuenta fiado sin cobrar, pero
        sí suma lo que se cobró ese día de ventas que habían quedado
        fiadas antes (movimientos de tipo 'cobro' en Caja), para que la
        tarjeta de Reportes coincida siempre con la de Caja."""
        metodos = self.db.get_ventas_conteo_por_metodo(fecha)
        total_ventas = (
            metodos['efectivo']['total'] + metodos['transferencia']['total']
            + metodos['posnet']['total']
            + self.db.get_total_cobros_dia(fecha))
        cantidad_ventas = self.db.get_cantidad_ventas_dia(fecha)
        return {'total_ventas': total_ventas, 'cantidad_ventas': cantidad_ventas}

    def _get_total_ventas(self) -> float:
        """
        Suma todas las ventas activas de la base de datos (excluye anuladas).

        Returns:
            float: Total acumulado de ventas activas
        """
        query = "SELECT COALESCE(SUM(total), 0) as total FROM sales WHERE status = 'active'"
        result = self.db.execute_query(query)
        return float(result[0]['total']) if result else 0.0

    def _get_ultima_venta(self) -> float:
        """
        Obtiene el monto de la última venta activa.

        Returns:
            float: Monto de la última venta activa
        """
        query = "SELECT total FROM sales WHERE status = 'active' ORDER BY date DESC LIMIT 1"
        result = self.db.execute_query(query)
        return float(result[0]['total']) if result else 0.0

    def _get_ultimas_ventas(self) -> list[dict[str, Any]]:
        """
        Obtiene todas las ventas ordenadas por fecha descendente.

        Returns:
            list: Lista de ventas con sus datos
        """
        query = """
            SELECT s.id, s.date, s.total, s.paid, s.`change`, s.status,
                   s.payment_method, c.nombre AS cliente
            FROM sales s LEFT JOIN clientes c ON c.id = s.cliente_id
            ORDER BY s.date DESC
        """
        result = self.db.execute_query(query) or []
        # Cómo se pagó cada venta, en palabras: una venta con pago dividido
        # muestra los métodos que la componen y una fiada, a quién.
        partes = {}
        for p in self.db.execute_query(
                "SELECT sale_id, payment_method FROM sale_payments "
                "ORDER BY id") or []:
            partes.setdefault(p['sale_id'], []).append(p['payment_method'])
        for v in result:
            metodo = v['payment_method'] or 'efectivo'
            if metodo == 'mixto' and partes.get(v['id']):
                v['metodo_texto'] = " + ".join(
                    _ETIQUETAS_METODO.get(m, m) for m in partes[v['id']])
            elif metodo == 'fiado':
                v['metodo_texto'] = ("Fiado · " + v['cliente'] if v['cliente']
                                     else "Fiado (sin cliente)")
            else:
                v['metodo_texto'] = _ETIQUETAS_METODO.get(metodo, 'Efectivo')
        return result

    def get_resumen_metodos(self, fecha: str) -> dict:
        """Cantidad de pagos y total por método de pago para un día, con
        la misma lógica que usa Caja (una venta 'mixto' se reparte entre
        los métodos reales que la componen, no queda como su propia
        categoría) para que los dos números coincidan siempre."""
        return self.db.get_ventas_conteo_por_metodo(fecha)

    def _get_productos_mas_vendidos(self) -> list[dict[str, Any]]:
        """
        Obtiene los productos más vendidos con cantidad total vendida y monto total.

        Returns:
            list: Lista de productos con estadísticas de ventas
        """
        query = """
            SELECT p.name as producto,
                   SUM(sd.quantity) as cantidad_vendida,
                   SUM(sd.quantity * sd.unit_price) as monto_total
            FROM sale_details sd
            JOIN products p ON sd.product_id = p.id
            JOIN sales s ON s.id = sd.sale_id
            WHERE s.status = 'active'
            GROUP BY p.id, p.name
            ORDER BY cantidad_vendida DESC
            LIMIT 10
        """
        result = self.db.execute_query(query)
        return result if result else []

    def _get_sale_details(self, sale_id: int) -> list[dict[str, Any]]:
        """
        Obtiene los detalles de una venta específica.

        Args:
            sale_id: ID de la venta

        Returns:
            list: Lista de detalles de productos de la venta
        """
        query = """
            SELECT p.name as producto, sd.quantity as cantidad,
                   p.unidad as unidad,
                   sd.unit_price as precio,
                   ROUND(sd.quantity * sd.unit_price, 2) as subtotal
            FROM sale_details sd
            JOIN products p ON sd.product_id = p.id
            WHERE sd.sale_id = ?
            ORDER BY sd.id
        """
        result = self.db.execute_query(query, (sale_id,))
        return result if result else []

    def _on_sale_double_click(self, event: Any) -> None:
        """
        Maneja el doble clic en una venta para mostrar su detalle.

        Args:
            event: Evento de doble clic
        """
        selected = self.report_form.tabla_ventas.selection()
        if not selected:
            return

        # Obtener el ID de la venta seleccionada
        item = self.report_form.tabla_ventas.item(selected[0])
        sale_id = item['values'][0]  # El ID está en la primera columna
        sale_date = item['values'][1]

        # El total se lee de la base (no del texto de la tabla, que lleva
        # formato de pesos y a veces la leyenda de anulada).
        fila = self.db.execute_query(
            "SELECT total FROM sales WHERE id = ?", (sale_id,))
        sale_total = float(fila[0]['total']) if fila else 0.0

        # Método de pago actual: se consulta a la base (no el texto de la
        # tabla) para tener siempre el valor crudo ('efectivo', 'mixto', etc.)
        result = self.db.execute_query(
            "SELECT payment_method FROM sales WHERE id = ?", (sale_id,))
        payment_method = result[0]['payment_method'] if result else 'efectivo'

        # Obtener los detalles de la venta
        details = self._get_sale_details(sale_id)

        # Se abre aunque no tenga productos registrados (así se puede ver y
        # corregir cómo se pagó); la ventana avisa que no hay productos.
        self.report_form.show_sale_detail(
            sale_id, sale_date, sale_total, payment_method, details)

    def update_sale_payment_method(self, sale_id: int, payment_method: str,
                                   cliente_id: int = None) -> None:
        """Corrige el método de pago de una venta (por si se cargó mal al
        momento de la venta). Refresca reportes para que el cambio se vea
        reflejado en los totales por método (y en Caja al volver a esa
        pantalla, que lee siempre de la base)."""
        self.db.update_sale_payment_method(
            sale_id, payment_method, cliente_id)
        self.refresh()

    def export_sales_to_excel(self) -> None:
        """Exporta el historial de ventas a Excel."""
        try:
            ventas = self._get_ultimas_ventas()
            productos_vendidos = self._get_productos_mas_vendidos()

            if not ventas:
                messagebox.showwarning(
                    "Sin datos", "No hay ventas para exportar.")
                return

            filename = self.export_service.export_sales_to_excel(
                ventas, productos_vendidos)

            if messagebox.askyesno(
                "Exportación exitosa",
                f"Archivo generado:\n{filename}\n\n¿Desea abrirlo?"
            ):
                os.startfile(filename)

        except Exception as e:
            messagebox.showerror(
                "Error al exportar",
                f"No se pudo exportar a Excel:\n{str(e)}"
            )

    def export_inventory_to_excel(self) -> None:
        """Exporta el inventario de productos a Excel."""
        try:
            query = "SELECT * FROM products WHERE archivado = 0 ORDER BY name"
            productos = self.db.execute_query(query)

            if not productos:
                messagebox.showwarning(
                    "Sin datos", "No hay productos para exportar.")
                return

            filename = self.export_service.export_inventory_to_excel(productos)

            if messagebox.askyesno(
                "Exportación exitosa",
                f"Archivo generado:\n{filename}\n\n¿Desea abrirlo?"
            ):
                os.startfile(filename)

        except Exception as e:
            messagebox.showerror(
                "Error al exportar",
                f"No se pudo exportar a Excel:\n{str(e)}"
            )

    def export_sales_report_to_pdf(self) -> None:
        """Exporta un reporte completo de ventas a PDF."""
        try:
            total_ventas = self._get_total_ventas()
            ultima_venta = self._get_ultima_venta()
            ventas = self._get_ultimas_ventas()
            productos_vendidos = self._get_productos_mas_vendidos()

            if not ventas:
                messagebox.showwarning(
                    "Sin datos", "No hay ventas para generar el reporte.")
                return

            filename = self.export_service.export_sales_report_to_pdf(
                total_ventas, ultima_venta, ventas, productos_vendidos
            )

            if messagebox.askyesno(
                "Reporte generado",
                f"Archivo generado:\n{filename}\n\n¿Desea abrirlo?"
            ):
                os.startfile(filename)

        except Exception as e:
            messagebox.showerror(
                "Error al generar reporte",
                f"No se pudo generar el PDF:\n{str(e)}"
            )

    def export_sale_ticket_to_pdf(
        self,
        sale_id: int,
        sale_date: str,
        payment_method: str,
        sale_total: float,
        sale_paid: float,
        sale_change: float,
        details: list[dict[str, Any]]
    ) -> None:
        """
        Exporta un ticket individual de venta a PDF, con lo que el negocio
        eligió mostrar (Personalizar ticket).

        Args:
            sale_id: ID de la venta
            sale_date: Fecha de la venta
            payment_method: Método de pago de la venta
            sale_total: Total de la venta
            sale_paid: Monto pagado
            sale_change: Cambio entregado
            details: Detalles de productos vendidos
        """
        try:
            pagos = self.db.execute_query(
                "SELECT payment_method AS method, amount FROM sale_payments "
                "WHERE sale_id = ?", (sale_id,))
            cli = self.db.execute_query(
                "SELECT c.nombre FROM sales s JOIN clientes c "
                "ON c.id = s.cliente_id WHERE s.id = ?", (sale_id,))
            filename = self.export_service.export_sale_ticket_to_pdf(
                sale_id, sale_date, payment_method, sale_total,
                sale_paid, sale_change, details,
                ticket_opciones.cargar(self.db),
                pagos=pagos, cliente=cli[0]['nombre'] if cli else None
            )

            if messagebox.askyesno(
                "Ticket generado",
                f"Archivo generado:\n{filename}\n\n¿Desea abrirlo?"
            ):
                os.startfile(filename)

        except Exception as e:
            messagebox.showerror(
                "Error al generar ticket",
                f"No se pudo generar el ticket:\n{str(e)}"
            )

    def cancel_sale(self, sale_id: int) -> None:
        """
        Anula una venta y reintegra el stock.

        Args:
            sale_id: ID de la venta a anular
        """
        # Verificar si la venta ya está anulada
        query = "SELECT status FROM sales WHERE id = ?"
        result = self.db.execute_query(query, (sale_id,))

        if not result:
            messagebox.showerror("Error", "Venta no encontrada")
            return

        if result[0]['status'] == 'cancelled':
            messagebox.showwarning(
                "Advertencia",
                "Esta venta ya está anulada"
            )
            return

        # Confirmar anulación
        if not messagebox.askyesno(
            "Confirmar Anulación",
            f"¿Está seguro de anular la venta N° {sale_id}?\n\n" +
            "Esta acción:\n" +
            "• Reintegrará el stock de los productos\n" +
            "• Marcará la venta como ANULADA\n" +
            "• No se podrá revertir\n\n" +
            "¿Continuar?"
        ):
            return

        # Pedir motivo
        from tkinter import simpledialog
        reason = simpledialog.askstring(
            "Motivo de Anulación",
            "Ingresá el motivo de la anulación:",
            parent=self.report_form
        )

        if not reason:
            reason = "Sin especificar"

        # Anular venta
        if self.db.cancel_sale(sale_id, reason):
            messagebox.showinfo(
                "Éxito",
                f"Venta N° {sale_id} anulada correctamente.\n" +
                "El stock ha sido reintegrado."
            )
            # Refrescar reportes
            self.refresh()
            # Refrescar lista de productos para mostrar stock actualizado
            if self.product_list:
                self.product_list.refresh()
        else:
            messagebox.showerror(
                "Error",
                "No se pudo anular la venta.\n" +
                "Verifique los logs para más detalles."
            )
