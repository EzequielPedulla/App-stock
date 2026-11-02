"""Servicio de exportación de reportes a PDF y Excel."""

from datetime import datetime
from pathlib import Path
from typing import Any

from app.utils import monto, texto_cantidad

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, mm
from reportlab.platypus import (
    SimpleDocTemplate,
    BaseDocTemplate,
    PageTemplate,
    Frame,
    Table,
    TableStyle,
    Paragraph,
    Spacer,
    PageBreak,
    HRFlowable,
    Image as RLImage
)
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
import io

from ..utils import formatear_fecha_hora


from xml.sax.saxutils import escape
from .ticket_opciones import completar as completar_opciones_ticket

class ExportService:
    """Servicio para exportar reportes a diferentes formatos."""

    def __init__(self) -> None:
        """Inicializa el servicio de exportación."""
        self.output_dir = Path("reportes")
        self.output_dir.mkdir(exist_ok=True)

    def export_sales_to_excel(
        self,
        ventas: list[dict[str, Any]],
        productos_vendidos: list[dict[str, Any]]
    ) -> str:
        """
        Exporta el historial de ventas a Excel.

        Args:
            ventas: Lista de ventas con sus datos
            productos_vendidos: Lista de productos vendidos con estadísticas

        Returns:
            str: Ruta del archivo generado
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = self.output_dir / f"ventas_{timestamp}.xlsx"

        wb = Workbook()

        # Hoja 1: Historial de Ventas
        ws_ventas = wb.active
        ws_ventas.title = "Historial de Ventas"

        # Encabezado
        headers = ["ID", "Fecha", "Total", "Pagado", "Cambio", "Estado"]
        ws_ventas.append(headers)

        # Estilo del encabezado
        header_fill = PatternFill(
            start_color="366092", end_color="366092", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF", size=12)
        header_alignment = Alignment(horizontal="center", vertical="center")

        for cell in ws_ventas[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = header_alignment

        # Datos de ventas
        for venta in ventas:
            fecha_str = formatear_fecha_hora(venta['date'])

            # Determinar el estado de la venta
            estado = venta.get('status', 'active')
            estado_texto = "ACTIVA" if estado == 'active' else "ANULADA"

            ws_ventas.append([
                venta['id'],
                fecha_str,
                float(venta['total']),
                float(venta['paid']),
                float(venta['change']),
                estado_texto
            ])

        # Formatear montos y estado
        for row in range(2, len(ventas) + 2):
            # Formatear montos
            for col in [3, 4, 5]:  # Total, Pagado, Cambio
                cell = ws_ventas.cell(row=row, column=col)
                cell.number_format = '$#,##0.00'
                cell.alignment = Alignment(horizontal="right")

            # Formatear estado
            estado_cell = ws_ventas.cell(
                row=row, column=6)  # Columna F (Estado)
            estado_cell.alignment = Alignment(horizontal="center")

            # Si la venta está anulada, aplicar formato rojo
            if estado_cell.value == "ANULADA":
                estado_cell.fill = PatternFill(
                    start_color="FFCCCC", end_color="FFCCCC", fill_type="solid"
                )
                estado_cell.font = Font(bold=True, color="CC0000")

        # Ajustar anchos de columna
        ws_ventas.column_dimensions['A'].width = 10
        ws_ventas.column_dimensions['B'].width = 20
        ws_ventas.column_dimensions['C'].width = 15
        ws_ventas.column_dimensions['D'].width = 15
        ws_ventas.column_dimensions['E'].width = 15
        ws_ventas.column_dimensions['F'].width = 12

        # Hoja 2: Productos Más Vendidos
        ws_productos = wb.create_sheet("Productos Vendidos")

        # Encabezado
        headers_prod = ["Producto", "Cantidad Vendida", "Monto Total"]
        ws_productos.append(headers_prod)

        for cell in ws_productos[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = header_alignment

        # Datos de productos
        for producto in productos_vendidos:
            ws_productos.append([
                producto['producto'],
                int(producto['cantidad_vendida']),
                float(producto['monto_total'])
            ])

        # Formatear
        for row in range(2, len(productos_vendidos) + 2):
            ws_productos.cell(row=row, column=2).alignment = Alignment(
                horizontal="center")
            cell = ws_productos.cell(row=row, column=3)
            cell.number_format = '$#,##0.00'
            cell.alignment = Alignment(horizontal="right")

        # Ajustar anchos
        ws_productos.column_dimensions['A'].width = 35
        ws_productos.column_dimensions['B'].width = 20
        ws_productos.column_dimensions['C'].width = 20

        # Agregar bordes a todas las celdas
        thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )

        for ws in [ws_ventas, ws_productos]:
            for row in ws.iter_rows():
                for cell in row:
                    cell.border = thin_border

        wb.save(filename)
        return str(filename)

    def export_estadistica_grupo(self, grupo: str, desde: str, hasta: str,
                                 r: dict, unidad: str) -> str:
        """Exporta la estadística de un grupo de productos (por día, por día
        de la semana y por semana) a Excel. Devuelve la ruta."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        nombre = "".join(c if c.isalnum() else "_" for c in grupo)
        filename = self.output_dir / f"estadistica_{nombre}_{timestamp}.xlsx"
        medida = {'kg': 'kilos', 'u': 'unidades'}.get(unidad, 'cantidad')
        negrita = Font(bold=True)
        cabecera_fill = PatternFill(
            start_color="366092", end_color="366092", fill_type="solid")
        cabecera_font = Font(bold=True, color="FFFFFF")

        wb = Workbook()
        ws = wb.active
        ws.title = "Resumen"
        ws.cell(row=1, column=1,
                value=f"{grupo}: del {desde} al {hasta}").font = Font(
                    bold=True, size=14)
        t = r['totales']
        for i, (etq, val) in enumerate((
                (f"Total vendido ({medida})", round(t['cantidad'], 3)),
                ("Total en pesos", round(t['monto'], 2)),
                ("Días con el local abierto", t['dias_abiertos']),
                (f"Promedio por día abierto ({medida})",
                 round(t['promedio'], 3))), start=3):
            ws.cell(row=i, column=1, value=etq).font = negrita
            ws.cell(row=i, column=2, value=val)
        ws.column_dimensions['A'].width = 38
        ws.column_dimensions['B'].width = 18

        def hoja(titulo, columnas, filas):
            h = wb.create_sheet(titulo)
            for c, texto in enumerate(columnas, start=1):
                celda = h.cell(row=1, column=c, value=texto)
                celda.fill, celda.font = cabecera_fill, cabecera_font
                h.column_dimensions[celda.column_letter].width = 22
            for fila in filas:
                h.append(fila)

        hoja("Por día", ["Fecha", "Día", f"Vendido ({medida})", "En pesos",
                         "Local abierto"],
             [(d['fecha'], ['Lunes', 'Martes', 'Miércoles', 'Jueves',
                            'Viernes', 'Sábado', 'Domingo'][d['dia_semana']],
               round(d['cantidad'], 3), round(d['monto'], 2),
               "Sí" if d['abierto'] else "No") for d in r['dias']])
        hoja("Por día de la semana",
             ["Día", f"Promedio ({medida})", "Días contados",
              "Mejor día", "Día más flojo"],
             [(s['dia'], round(s['promedio'], 3), s['dias'],
               round(s['mejor'], 3), round(s['peor'], 3))
              for s in r['semana_dia']])
        hoja("Por semana",
             ["Desde", "Hasta", f"Vendido ({medida})", "En pesos",
              "Días abiertos", "Cambio vs semana anterior (%)"],
             [(s['desde'], s['hasta'], round(s['cantidad'], 3),
               round(s['monto'], 2), s['dias_abiertos'],
               None if s['variacion'] is None else round(s['variacion'], 1))
              for s in r['semanas']])
        wb.save(filename)
        return str(filename)

    def export_period_summary_to_excel(self, desde: str, hasta: str,
                                       resumen: dict) -> str:
        """Exporta el resumen de un período (totales, día por día y
        productos más vendidos) a Excel. Devuelve la ruta del archivo."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = self.output_dir / f"resumen_{desde}_a_{hasta}_{timestamp}.xlsx"
        t = resumen['totales']

        wb = Workbook()
        ws = wb.active
        ws.title = "Resumen"
        header_fill = PatternFill(
            start_color="366092", end_color="366092", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF", size=12)

        def titulo(fila, texto):
            ws.cell(row=fila, column=1, value=texto).font = Font(
                bold=True, size=14)

        ws.cell(row=1, column=1,
                value=f"Resumen del {desde} al {hasta}").font = Font(
                    bold=True, size=16)
        filas = [
            ("Total vendido (cobrado)", t['vendido']),
            ("  Efectivo", t['efectivo']),
            ("  Transferencia", t['transferencia']),
            ("  Posnet", t['posnet']),
            ("  Cobros de fiados", t['cobros']),
            ("Gastos (incluye lo pagado de bolsillo del dueño)", t['gastos']),
            ("  de los cuales, pagado de bolsillo del dueño", t['bolsillo']),
            ("Resultado (vendido - gastos)", t['resultado']),
            ("Retiros del dueño", t['retiros']),
            ("Fiado otorgado en el período", t['fiado']),
            ("Fiado pendiente de cobro (total actual)", t['fiado_pendiente']),
            ("Ventas realizadas (incluye fiadas)", t['ventas']),
            ("Ticket promedio", t['ticket_promedio']),
        ]
        for i, (nombre, valor) in enumerate(filas, start=3):
            ws.cell(row=i, column=1, value=nombre)
            c = ws.cell(row=i, column=2, value=float(valor))
            if nombre not in ("Ventas realizadas (incluye fiadas)",):
                c.number_format = '$#,##0.00'

        fila = len(filas) + 5
        titulo(fila, "Día por día")
        fila += 1
        for col, h in enumerate(
                ["Fecha", "Ventas", "Vendido", "Gastos", "Resultado"], 1):
            c = ws.cell(row=fila, column=col, value=h)
            c.fill, c.font = header_fill, header_font
        for d in resumen['dias']:
            fila += 1
            ws.cell(row=fila, column=1, value=d['fecha'])
            ws.cell(row=fila, column=2, value=d['ventas'])
            for col, k in ((3, 'vendido'), (4, 'gastos'), (5, 'resultado')):
                ws.cell(row=fila, column=col, value=float(d[k])
                        ).number_format = '$#,##0.00'

        fila += 2
        titulo(fila, "Productos más vendidos")
        fila += 1
        for col, h in enumerate(["Producto", "Unidades", "Monto"], 1):
            c = ws.cell(row=fila, column=col, value=h)
            c.fill, c.font = header_fill, header_font
        for p in resumen['productos']:
            fila += 1
            ws.cell(row=fila, column=1, value=p['producto'])
            ws.cell(row=fila, column=2, value=int(p['cantidad']))
            ws.cell(row=fila, column=3, value=float(p['monto'])
                    ).number_format = '$#,##0.00'

        ws.column_dimensions['A'].width = 42
        for col in 'BCDE':
            ws.column_dimensions[col].width = 18
        wb.save(filename)
        return str(filename)

    def export_inventory_to_excel(self, productos: list[dict[str, Any]]) -> str:
        """
        Exporta el inventario de productos a Excel.

        Args:
            productos: Lista de productos con sus datos

        Returns:
            str: Ruta del archivo generado
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = self.output_dir / f"inventario_{timestamp}.xlsx"

        wb = Workbook()
        ws = wb.active
        ws.title = "Inventario"

        # Encabezado
        headers = ["ID", "Código de Barras", "Nombre", "Precio", "Stock"]
        ws.append(headers)

        # Estilo del encabezado
        header_fill = PatternFill(
            start_color="2E7D32", end_color="2E7D32", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF", size=12)
        header_alignment = Alignment(horizontal="center", vertical="center")

        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = header_alignment

        # Datos
        for producto in productos:
            ws.append([
                producto['id'],
                producto['barcode'],
                producto['name'],
                float(producto['price']),
                producto['stock']
            ])

        # Formatear
        for row in range(2, len(productos) + 2):
            # Precio
            cell = ws.cell(row=row, column=4)
            cell.number_format = '$#,##0.00'
            cell.alignment = Alignment(horizontal="right")

            # Stock
            stock_cell = ws.cell(row=row, column=5)
            stock_cell.alignment = Alignment(horizontal="center")

            # Resaltar stock bajo (< 10)
            if stock_cell.value and stock_cell.value < 10:
                stock_cell.fill = PatternFill(
                    start_color="FFCCCC", end_color="FFCCCC", fill_type="solid")
                stock_cell.font = Font(bold=True, color="CC0000")

        # Ajustar anchos
        ws.column_dimensions['A'].width = 8
        ws.column_dimensions['B'].width = 18
        ws.column_dimensions['C'].width = 35
        ws.column_dimensions['D'].width = 15
        ws.column_dimensions['E'].width = 12

        # Bordes
        thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )

        for row in ws.iter_rows():
            for cell in row:
                cell.border = thin_border

        wb.save(filename)
        return str(filename)

    def export_sales_report_to_pdf(
        self,
        total_ventas: float,
        ultima_venta: float,
        ventas: list[dict[str, Any]],
        productos_vendidos: list[dict[str, Any]]
    ) -> str:
        """
        Exporta un reporte completo de ventas a PDF con gráficos.

        Args:
            total_ventas: Total acumulado de ventas
            ultima_venta: Monto de la última venta
            ventas: Lista de ventas recientes
            productos_vendidos: Lista de productos más vendidos

        Returns:
            str: Ruta del archivo generado
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = self.output_dir / f"reporte_ventas_{timestamp}.pdf"

        doc = SimpleDocTemplate(
            str(filename),
            pagesize=letter,
            rightMargin=72,
            leftMargin=72,
            topMargin=72,
            bottomMargin=18
        )

        story = []
        styles = getSampleStyleSheet()

        # Estilos personalizados
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#1e88e5'),
            spaceAfter=30,
            alignment=TA_CENTER,
            fontName='Helvetica-Bold'
        )

        subtitle_style = ParagraphStyle(
            'CustomSubtitle',
            parent=styles['Heading2'],
            fontSize=16,
            textColor=colors.HexColor('#2c3e50'),
            spaceAfter=12,
            spaceBefore=12,
            fontName='Helvetica-Bold'
        )

        # Título
        story.append(Paragraph("Reporte de Ventas", title_style))
        story.append(Paragraph(
            f"Generado el {datetime.now().strftime('%d/%m/%Y %H:%M')}",
            styles['Normal']
        ))
        story.append(Spacer(1, 0.3 * inch))

        # Resumen de ventas
        story.append(Paragraph("Resumen General", subtitle_style))

        resumen_data = [
            ['Total de Ventas:', f'${total_ventas:,.2f}'],
            ['Última Venta:', f'${ultima_venta:,.2f}'],
            ['Número de Ventas:', str(len(ventas))]
        ]

        resumen_table = Table(resumen_data, colWidths=[3 * inch, 2 * inch])
        resumen_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#ecf0f1')),
            ('BACKGROUND', (1, 0), (1, -1), colors.HexColor('#d5dbdb')),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#2c3e50')),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 12),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
            ('TOPPADDING', (0, 0), (-1, -1), 12),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#bdc3c7'))
        ]))

        story.append(resumen_table)
        story.append(Spacer(1, 0.4 * inch))

        # Gráfico de productos más vendidos
        if productos_vendidos:
            story.append(Paragraph("Productos Más Vendidos", subtitle_style))

            # Generar gráfico
            img_buffer = self._create_products_chart(productos_vendidos)
            if img_buffer:
                img = RLImage(img_buffer, width=5 * inch, height=3 * inch)
                story.append(img)
                story.append(Spacer(1, 0.3 * inch))

            # Tabla de productos
            prod_data = [['Producto', 'Cantidad', 'Monto Total']]
            for prod in productos_vendidos[:10]:
                prod_data.append([
                    prod['producto'][:30],
                    str(int(prod['cantidad_vendida'])),
                    f"${float(prod['monto_total']):,.2f}"
                ])

            prod_table = Table(
                prod_data, colWidths=[3.5 * inch, 1 * inch, 1.5 * inch])
            prod_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#26a69a')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 11),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('FONTSIZE', (0, 1), (-1, -1), 10),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1),
                 [colors.white, colors.HexColor('#f5f5f5')])
            ]))

            story.append(prod_table)

        # Nueva página para historial
        story.append(PageBreak())
        story.append(Paragraph("Historial de Ventas", subtitle_style))
        story.append(Spacer(1, 0.2 * inch))

        # Tabla de ventas (mostrar las últimas 20)
        ventas_data = [['ID', 'Fecha', 'Total']]
        for venta in ventas[:20]:
            fecha_str = formatear_fecha_hora(venta['date'])

            ventas_data.append([
                str(venta['id']),
                fecha_str,
                f"${float(venta['total']):,.2f}"
            ])

        ventas_table = Table(
            ventas_data, colWidths=[0.8 * inch, 2.5 * inch, 1.5 * inch])
        ventas_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e88e5')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 11),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1),
             [colors.white, colors.HexColor('#e3f2fd')])
        ]))

        story.append(ventas_table)

        # Pie de página
        story.append(Spacer(1, 0.5 * inch))
        footer_text = f"Total de ventas mostradas: {len(ventas[:20])} de {len(ventas)}"
        story.append(Paragraph(footer_text, styles['Italic']))

        doc.build(story)
        return str(filename)

    def export_sale_ticket_to_pdf(
        self,
        sale_id: int,
        sale_date: str,
        payment_method: str,
        sale_total: float,
        sale_paid: float,
        sale_change: float,
        details: list[dict[str, Any]],
        opciones: dict = None,
        pagos: list[dict[str, Any]] = None,
        cliente: str = None
    ) -> str:
        """
        Exporta un ticket/recibo de venta individual a PDF, pensado para
        imprimirse en una impresora térmica de 58mm de rollo (48-50mm de
        ancho útil de impresión).

        Args:
            sale_id: ID de la venta (solo se usa para nombrar el archivo;
                no se imprime en el ticket, no le sirve al cliente)
            sale_date: Fecha de la venta (ya formateada, con hora)
            payment_method: Método de pago ('efectivo', 'mixto', etc.)
            sale_total: Total de la venta
            sale_paid: Monto pagado
            sale_change: Cambio entregado
            details: Detalles de los productos vendidos
            opciones: Qué mostrar en el ticket (ver ticket_opciones); si no
                se pasan, se usan las de por defecto
            pagos: Cómo se pagó, para ventas con pago dividido o fiado:
                lista de {'method': str, 'amount': float}
            cliente: Nombre del cliente al que se le fió (si hubo fiado)

        Returns:
            str: Ruta del archivo generado
        """
        op = completar_opciones_ticket(opciones)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = self.output_dir / f"ticket_venta_{sale_id}_{timestamp}.pdf"

        ancho_pagina = 58 * mm
        margen = 3 * mm
        margen_vertical = 3 * mm
        ancho_util = ancho_pagina - (2 * margen)

        story = []
        styles = getSampleStyleSheet()

        titulo_style = ParagraphStyle(
            'TicketTitulo', parent=styles['Normal'],
            fontName='Helvetica-Bold', fontSize=12, alignment=TA_CENTER,
            leading=14)
        subtitulo_style = ParagraphStyle(
            'TicketSubtitulo', parent=styles['Normal'],
            fontName='Helvetica', fontSize=7.5, alignment=TA_CENTER,
            leading=9, textColor=colors.HexColor('#555555'))
        normal_style = ParagraphStyle(
            'TicketNormal', parent=styles['Normal'],
            fontName='Helvetica', fontSize=8.5, leading=10.5)
        celda_style = ParagraphStyle(
            'TicketCelda', parent=normal_style, fontSize=7.8, leading=9.4)
        celda_header_style = ParagraphStyle(
            'TicketCeldaHeader', parent=celda_style,
            fontName='Helvetica-Bold')
        celda_header_derecha_style = ParagraphStyle(
            'TicketCeldaHeaderDerecha', parent=celda_header_style,
            alignment=TA_RIGHT)
        celda_derecha_style = ParagraphStyle(
            'TicketCeldaDerecha', parent=celda_style, alignment=TA_RIGHT)
        derecha_style = ParagraphStyle(
            'TicketDerecha', parent=normal_style, alignment=TA_RIGHT)
        celda_nombre_style = ParagraphStyle(
            'TicketCeldaNombre', parent=celda_style,
            fontName='Helvetica-Bold')
        celda_derecha_negrita = ParagraphStyle(
            'TicketCeldaDerechaNegrita', parent=celda_style,
            fontName='Helvetica-Bold', alignment=TA_RIGHT)
        negrita_style = ParagraphStyle(
            'TicketNegrita', parent=normal_style, fontName='Helvetica-Bold')
        negrita_derecha_style = ParagraphStyle(
            'TicketNegritaDerecha', parent=negrita_style, alignment=TA_RIGHT)
        total_label_style = ParagraphStyle(
            'TicketTotalEtiqueta', parent=normal_style,
            fontName='Helvetica-Bold', fontSize=12.5, leading=15)
        total_style = ParagraphStyle(
            'TicketTotal', parent=normal_style,
            fontName='Helvetica-Bold', fontSize=12.5, alignment=TA_RIGHT,
            leading=15)
        pie_style = ParagraphStyle(
            'TicketPie', parent=styles['Normal'],
            fontName='Helvetica-Oblique', fontSize=6.5,
            alignment=TA_CENTER, textColor=colors.HexColor('#777777'),
            leading=8)

        metodo_labels = {
            'efectivo': 'Efectivo',
            'transferencia': 'Transferencia',
            'posnet': 'Posnet',
            'fiado': 'A cuenta (fiado)',
            'mixto': 'Pago dividido',
        }

        # Líneas separadoras como filete real (no texto "="/"-"): se arman
        # con Spacer explícito antes/después en vez de spaceBefore/
        # spaceAfter, para que el alto que ocupan se pueda medir con
        # wrap() más abajo (ver por qué, en el comentario de alto_pagina).
        def _agregar_linea(fuerte: bool) -> None:
            story.append(Spacer(1, 1.5 * mm))
            story.append(HRFlowable(
                width="100%",
                thickness=0.8 if fuerte else 0.4,
                color=colors.black if fuerte else colors.HexColor('#999999'),
                spaceBefore=0, spaceAfter=0
            ))
            story.append(Spacer(1, 1.5 * mm))

        # Encabezado
        hay_encabezado = False
        if op['negocio']:
            story.append(Paragraph(escape(op['negocio']), titulo_style))
            hay_encabezado = True
        if op['linea_extra']:
            story.append(Paragraph(escape(op['linea_extra']), subtitulo_style))
            hay_encabezado = True
        if op['mostrar_titulo']:
            story.append(Paragraph("Ticket de venta", subtitulo_style))
            hay_encabezado = True
        if hay_encabezado:
            _agregar_linea(fuerte=True)

        # Datos de la venta (el N° de venta/del día es interno, no se
        # muestra en el ticket: no le sirve al cliente)
        hay_datos = False
        if op['mostrar_fecha']:
            story.append(Paragraph(f"Fecha: {sale_date}", normal_style))
            hay_datos = True
        if op['mostrar_pago']:
            story.append(Paragraph(
                f"Pago: {metodo_labels.get(payment_method, 'Efectivo')}",
                normal_style))
            hay_datos = True
        if hay_datos:
            _agregar_linea(fuerte=False)

        # Tabla de productos: todas las celdas usan Paragraph (no strings
        # sueltos), así un nombre largo o un monto grande se acomodan en
        # una segunda línea en vez de pisar la columna de al lado.
        # Cada producto en dos renglones (nombre completo y, abajo,
        # "cantidad x precio" con el subtotal a la derecha): en papel de
        # 58mm se lee mucho mejor que una tabla de cuatro columnas.
        con_unit = op['mostrar_precio_unitario']
        mitad = ancho_util * 0.62
        filas = []
        estilos = [
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ]
        for detail in details:
            nombre = escape(str(detail['producto']))
            unidad = detail.get('unidad') or 'u'
            cantidad = texto_cantidad(detail['cantidad'], unidad)
            sufijo = "/kg" if unidad == 'kg' else ""
            subtotal = Paragraph(f"{monto(detail['subtotal'])}",
                                 celda_derecha_negrita)
            if con_unit:
                filas.append([Paragraph(nombre, celda_nombre_style), ''])
                estilos.append(('SPAN', (0, len(filas) - 1),
                                (1, len(filas) - 1)))
                filas.append([Paragraph(
                    f"{cantidad} x {monto(detail['precio'])}{sufijo}",
                    celda_style),
                    subtotal])
            else:
                filas.append([Paragraph(f"{cantidad} x {nombre}",
                                        celda_nombre_style), subtotal])
            estilos.append(('BOTTOMPADDING', (0, len(filas) - 1),
                            (1, len(filas) - 1), 4))
        if filas:
            products_table = Table(filas, colWidths=[mitad,
                                                     ancho_util - mitad])
            products_table.setStyle(TableStyle(estilos))
            story.append(products_table)
        _agregar_linea(fuerte=False)

        # Totales: etiqueta a la izquierda, monto a la derecha, siempre
        # alineados. Se ve cuánto es, cuánto pagó y cuánto quedó pendiente.
        nombres_pago = {'efectivo': 'Efectivo',
                        'transferencia': 'Transferencia',
                        'posnet': 'Posnet', 'fiado': 'A cuenta (fiado)'}
        pagos = [pg for pg in (pagos or []) if float(pg['amount']) > 0.005]
        a_cuenta = 0.0
        if payment_method == 'fiado':
            a_cuenta = sale_total
        elif pagos:
            a_cuenta = sum(float(pg['amount']) for pg in pagos
                           if pg['method'] == 'fiado')
        if payment_method == 'fiado' or (payment_method == 'mixto' and pagos):
            pagado = sale_total - a_cuenta
        else:
            pagado = sale_paid
        filas_tot = [("TOTAL", f"{monto(sale_total)}", total_label_style,
                      total_style)]
        mostrar_pago = op['mostrar_pagado_vuelto']
        if mostrar_pago or a_cuenta > 0.005:
            if payment_method == 'mixto' and pagos and mostrar_pago:
                for pg in pagos:
                    if pg['method'] == 'fiado':
                        continue
                    filas_tot.append((
                        nombres_pago.get(pg['method'], pg['method']),
                        f"{monto(float(pg['amount']))}",
                        normal_style, derecha_style))
            if mostrar_pago:
                filas_tot.append(("Pagó", f"{monto(max(pagado, 0))}",
                                  negrita_style, negrita_derecha_style))
                if sale_change > 0.005:
                    filas_tot.append(("Vuelto", f"{monto(sale_change)}",
                                      normal_style, derecha_style))
            if a_cuenta > 0.005:
                filas_tot.append(("Queda a deber", f"{monto(a_cuenta)}",
                                  negrita_style, negrita_derecha_style))
        tabla_tot = Table(
            [[Paragraph(l, sl), Paragraph(v, sv)]
             for l, v, sl, sv in filas_tot],
            colWidths=[ancho_util * 0.55, ancho_util * 0.45])
        tabla_tot.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 1),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
        ]))
        story.append(tabla_tot)
        if a_cuenta > 0.005 and cliente:
            story.append(Spacer(1, 1.5 * mm))
            story.append(Paragraph(f"Cliente: {escape(cliente)}", normal_style))

        _agregar_linea(fuerte=True)

        # Pie de página
        if op['pie']:
            story.append(Paragraph(escape(op['pie']), subtitulo_style))
        if op['mostrar_generado']:
            story.append(Paragraph(
                f"Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')}",
                pie_style
            ))

        # La impresora es de rollo continuo, pero reportlab necesita un
        # tamaño de página fijo de antemano. En vez de adivinar el alto
        # (un nombre largo o un monto grande pueden ocupar más líneas de
        # lo esperado y desbordar a una segunda página), se mide el alto
        # real que ocupa cada elemento ya armado y se arma la página a
        # medida: así el ticket entra siempre en una sola hoja.
        alto_contenido = 0.0
        for flowable in story:
            _, alto = flowable.wrap(ancho_util, 5000)
            alto_contenido += alto
        alto_pagina = alto_contenido + (2 * margen_vertical) + (2 * mm)

        # No se usa SimpleDocTemplate: su Frame interno agrega 6pt de
        # padding propio a cada lado (además del margen ya puesto acá),
        # lo que desajustaba el ancho/alto real respecto de lo medido
        # arriba. Con un Frame armado a mano, el padding es el margen
        # elegido y nada más, así la medición de arriba es exacta.
        doc = BaseDocTemplate(
            str(filename),
            pagesize=(ancho_pagina, alto_pagina),
            leftMargin=0, rightMargin=0, topMargin=0, bottomMargin=0
        )
        frame = Frame(
            0, 0, ancho_pagina, alto_pagina,
            leftPadding=margen, rightPadding=margen,
            topPadding=margen_vertical, bottomPadding=margen_vertical,
            id='ticket'
        )
        doc.addPageTemplates([PageTemplate(id='ticket', frames=[frame])])
        doc.build(story)
        return str(filename)

    def _create_products_chart(
        self, productos_vendidos: list[dict[str, Any]]
    ) -> io.BytesIO | None:
        """
        Crea un gráfico de barras de productos más vendidos.

        Args:
            productos_vendidos: Lista de productos con cantidades vendidas

        Returns:
            BytesIO: Buffer con la imagen del gráfico, o None si hay error
        """
        try:
            top_productos = productos_vendidos[:5]
            nombres = [p['producto'][:20] for p in top_productos]
            cantidades = [int(p['cantidad_vendida']) for p in top_productos]

            fig = Figure(figsize=(6, 3.5), dpi=100)
            ax = fig.add_subplot(111)

            colores = ['#1e88e5', '#26a69a', '#66bb6a', '#ffa726', '#ef5350']

            bars = ax.bar(nombres, cantidades, color=colores[:len(nombres)],
                          width=0.65, edgecolor='white', linewidth=1.5, alpha=0.9)

            ax.yaxis.grid(True, linestyle='--', alpha=0.3, color='gray')
            ax.set_axisbelow(True)

            ax.set_ylabel('Unidades Vendidas', fontsize=10, weight='bold')
            ax.set_xlabel('Productos', fontsize=10, weight='bold')
            ax.set_title('Top 5 Productos Más Vendidos',
                         fontsize=12, weight='bold', pad=10)

            plt.setp(ax.xaxis.get_majorticklabels(),
                     rotation=35, ha='right', fontsize=9)

            for bar, cantidad in zip(bars, cantidades):
                height = bar.get_height()
                ax.text(bar.get_x() + bar.get_width() / 2, height,
                        f'{cantidad}',
                        ha='center', va='bottom', fontsize=10, weight='bold')

            ax.set_ylim(0, max(cantidades) * 1.15)

            fig.tight_layout()

            buffer = io.BytesIO()
            fig.savefig(buffer, format='png', bbox_inches='tight', dpi=100)
            buffer.seek(0)
            plt.close(fig)

            return buffer

        except Exception as e:
            print(f"Error al crear gráfico: {e}")
            return None
