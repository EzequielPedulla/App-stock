import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from tkinter import messagebox

from ..security import owner_lock, money


from ..utils import parse_monto, numero_monto, texto_monto

class CajaForm(ttk.Frame):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        self.pack(fill=BOTH, expand=True)
        self.caja_controller = None  # Lo setea el controlador
        self.tipo_seleccionado = 'gasto'
        self.forma_pago_seleccionada = 'efectivo'
        self._create_widgets()

    def _create_widgets(self):
        # Título
        ttk.Label(
            self, text="Caja", font=("Segoe UI", 27, "bold")
        ).pack(anchor=W, pady=(0, 15))

        # ===== Navegación entre días: por defecto se ve hoy, pero se
        # puede ir para atrás a revisar días anteriores (editables solo
        # si esa caja quedó sin cerrar) y volver a hoy con un botón. =====
        nav_row = ttk.Frame(self)
        nav_row.pack(fill=X, pady=(0, 10))
        self.dia_anterior_button = ttk.Button(
            nav_row, text="◀ Día anterior", bootstyle="secondary", width=14)
        self.dia_anterior_button.pack(side=LEFT)
        self.fecha_label = ttk.Label(
            nav_row, text="Hoy", font=("Segoe UI", 17, "bold"))
        self.fecha_label.pack(side=LEFT, padx=15)
        self.dia_siguiente_button = ttk.Button(
            nav_row, text="Día siguiente ▶", bootstyle="secondary", width=14)
        self.dia_siguiente_button.pack(side=LEFT)
        self.volver_hoy_button = ttk.Button(
            nav_row, text="Volver a hoy", bootstyle="info", width=12)
        # Se muestra/oculta según el día que se esté viendo (ver update_fecha).

        # Aviso si un día anterior quedó sin cerrar la caja, con acceso
        # directo para terminarlo (ver update_aviso_pendiente).
        self.aviso_pendiente_frame = ttk.Frame(
            self, bootstyle="warning", padding=10)
        self.aviso_pendiente_label = ttk.Label(
            self.aviso_pendiente_frame, text="",
            font=("Segoe UI", 13, "bold"), bootstyle="inverse-warning")
        self.aviso_pendiente_label.pack(side=LEFT)
        self.ir_a_pendiente_button = ttk.Button(
            self.aviso_pendiente_frame, text="Ir a ese día",
            bootstyle="dark", width=14)
        self.ir_a_pendiente_button.pack(side=RIGHT)

        self.estado_label = ttk.Label(
            self, text="", font=("Segoe UI", 15, "bold"), foreground="#c0392b")
        self.estado_label.pack(anchor=W, pady=(0, 10))

        # ===== Resultado del día: el número más importante de la
        # pantalla, arriba de todo, bien grande. Se muestra como una
        # cuenta simple: total vendido menos total gastado = resultado,
        # para que se entienda de un vistazo de dónde sale ese número. =====
        resultado_card = ttk.Frame(self, bootstyle="light", padding=20)
        resultado_card.pack(fill=X, pady=(0, 15))

        cuenta_row = ttk.Frame(resultado_card)
        cuenta_row.pack(fill=X)

        ventas_col = ttk.Frame(cuenta_row)
        ventas_col.pack(side=LEFT)
        ttk.Label(
            ventas_col, text="Total Ventas", font=("Segoe UI", 17)
        ).pack(anchor=W)
        self.label_total_ventas_dia = ttk.Label(
            ventas_col, text="$0.00", font=("Segoe UI", 25, "bold"),
            bootstyle="success")
        self.label_total_ventas_dia.pack(anchor=W)

        ttk.Label(
            cuenta_row, text="−", font=("Segoe UI", 25)
        ).pack(side=LEFT, padx=15, pady=(20, 0))

        gastos_col = ttk.Frame(cuenta_row)
        gastos_col.pack(side=LEFT)
        ttk.Label(
            gastos_col, text="Total Gastos", font=("Segoe UI", 17)
        ).pack(anchor=W)
        self.label_total_gastos_dia = ttk.Label(
            gastos_col, text="$0.00", font=("Segoe UI", 25, "bold"),
            bootstyle="danger")
        self.label_total_gastos_dia.pack(anchor=W)

        ttk.Label(
            cuenta_row, text="=", font=("Segoe UI", 25)
        ).pack(side=LEFT, padx=15, pady=(20, 0))

        resultado_col = ttk.Frame(cuenta_row)
        resultado_col.pack(side=LEFT)
        ttk.Label(
            resultado_col, text="Resultado de hoy", font=("Segoe UI", 17)
        ).pack(anchor=W)
        self.label_resultado_dia = ttk.Label(
            resultado_col, text="$0.00", font=("Segoe UI", 35, "bold"),
            bootstyle="success")
        self.label_resultado_dia.pack(anchor=W)

        ttk.Label(
            resultado_card,
            text="No cuenta lo fiado (todavía no se cobró) ni los retiros "
                 "del dueño. Los gastos incluyen lo que pagó el dueño de "
                 "su bolsillo.",
            font=("Segoe UI", 13), foreground="#566573"
        ).pack(anchor=W, pady=(10, 0))

        # ===== Fila de tarjetas: ventas del día por método =====
        ventas_row = ttk.Frame(self)
        ventas_row.pack(fill=X, pady=(0, 15))

        self.label_ventas_efectivo = self._stat_card(
            ventas_row, "Ventas Efectivo", "success")
        self.label_ventas_transferencia = self._stat_card(
            ventas_row, "Ventas Transferencia", "info")
        self.label_ventas_posnet = self._stat_card(
            ventas_row, "Ventas Posnet", "info")
        self.label_ventas_fiado = self._stat_card(
            ventas_row, "Ventas Fiado (no cobradas)", "secondary")

        # ===== Card de fondo inicial y egresos =====
        resumen_card = ttk.Frame(self, bootstyle="light", padding=20)
        resumen_card.pack(fill=X, pady=(0, 15))

        ttk.Label(
            resumen_card, text="Fondo, ingresos y egresos del día",
            font=("Segoe UI", 18, "bold")
        ).grid(row=0, column=0, columnspan=4, sticky=W, pady=(0, 15))

        # Fondo inicial (editable)
        ttk.Label(resumen_card, text="Fondo inicial:",
                 font=("Segoe UI", 15)).grid(row=1, column=0, sticky=W, pady=4)
        fondo_frame = ttk.Frame(resumen_card)
        fondo_frame.grid(row=1, column=1, sticky=W, padx=(10, 30))
        self.fondo_inicial_entry = ttk.Entry(fondo_frame, width=12, font=("Segoe UI", 15))
        self.fondo_inicial_entry.pack(side=LEFT)
        self.guardar_fondo_button = ttk.Button(
            fondo_frame, text="Guardar", width=9, bootstyle="secondary")
        self.guardar_fondo_button.pack(side=LEFT, padx=(5, 0))

        self._resumen_label("Ingresos (plata que entró):", 1, 2, resumen_card, "label_total_ingresos")
        self._resumen_label("Gastos en efectivo:", 2, 0, resumen_card, "label_total_gastos_efectivo")
        self._resumen_label("Gastos por transferencia:", 2, 2, resumen_card, "label_total_gastos_transferencia")
        self._resumen_label("Total Retiros:", 3, 0, resumen_card, "label_total_retiros")
        self._resumen_label("Gastos de bolsillo del dueño:", 3, 2, resumen_card, "label_total_bolsillo")
        self._resumen_label("Cobros de fiado:", 4, 0, resumen_card, "label_total_cobros")

        ttk.Label(
            resumen_card,
            text="Lo pagado/cobrado por transferencia o posnet no afecta el "
                 "efectivo de la caja. Lo pagado de bolsillo del dueño es "
                 "gasto, pero tampoco sale del cajón.",
            font=("Segoe UI", 13), foreground="#566573"
        ).grid(row=5, column=0, columnspan=4, sticky=W, pady=(8, 0))

        # ===== Banner de efectivo esperado (color según el signo) =====
        efectivo_card = ttk.Frame(self, bootstyle="light", padding=20)
        efectivo_card.pack(fill=X, pady=(0, 15))

        ttk.Label(
            efectivo_card, text="Efectivo esperado en caja",
            font=("Segoe UI", 17)
        ).pack(side=LEFT)
        self.label_efectivo_esperado = ttk.Label(
            efectivo_card, text="$0.00", font=("Segoe UI", 25, "bold"),
            bootstyle="success")
        self.label_efectivo_esperado.pack(side=LEFT, padx=(15, 0))

        self.cerrar_button = ttk.Button(
            efectivo_card, text="🔒 Cerrar Caja", bootstyle="danger", width=18)
        self.cerrar_button.pack(side=RIGHT)

        # ===== Card para agregar movimientos =====
        mov_card = ttk.Frame(self, bootstyle="light", padding=20)
        mov_card.pack(fill=X, pady=(0, 15))

        ttk.Label(
            mov_card, text="Agregar gasto / retiro / pago de bolsillo",
            font=("Segoe UI", 18, "bold")
        ).pack(anchor=W, pady=(0, 10))

        tipo_row = ttk.Frame(mov_card)
        tipo_row.pack(fill=X, pady=(0, 10))
        self.tipo_buttons = {}
        # En dos filas (3 + 2): en una sola fila no entraban en un monitor
        # chico.
        for i, (tipo, label) in enumerate((
            ('gasto', 'Gastos'),
            ('retiro', 'Retiro'),
            ('bolsillo', 'Bolsillo del dueño'),
            ('ingreso', 'Ingreso a la caja'),
            ('cobro', 'Cobros (fiado)'),
        )):
            btn = ttk.Button(
                tipo_row, text=label, width=18,
                bootstyle="primary" if tipo == 'gasto' else "secondary",
                command=lambda t=tipo: self._select_tipo(t)
            )
            btn.grid(row=i // 3, column=i % 3, padx=(0, 5), pady=(0, 5),
                     sticky=W)
            self.tipo_buttons[tipo] = btn

        # Forma de pago: aplica a gastos (efectivo/transferencia) y a
        # cobros de fiado (efectivo/transferencia/posnet, como una venta).
        # Un retiro siempre es efectivo por definición, el bolsillo del
        # dueño ya está separado como su propia categoría, y el ingreso a
        # la caja también queda fijo en efectivo (es plata física).
        self.forma_pago_row = ttk.Frame(mov_card)
        self.forma_pago_row.pack(fill=X, pady=(0, 10))
        self.forma_pago_pregunta_label = ttk.Label(
            self.forma_pago_row, text="¿Cómo se pagó este gasto?",
            font=("Segoe UI", 13), foreground="#566573")
        self.forma_pago_pregunta_label.pack(side=LEFT, padx=(0, 10))
        self.forma_pago_buttons = {}
        for forma, label in (('efectivo', 'Efectivo (caja)'),
                             ('transferencia', 'Transferencia'),
                             ('posnet', 'Posnet'),
                             ('dividido', 'Dividido')):
            btn = ttk.Button(
                self.forma_pago_row, text=label, width=15,
                bootstyle="primary" if forma == 'efectivo' else "secondary",
                command=lambda f=forma: self._select_forma_pago(f)
            )
            btn.pack(side=LEFT, padx=(0, 5))
            self.forma_pago_buttons[forma] = btn
        # Posnet solo tiene sentido para cobros, no para gastos: el tipo
        # por defecto es 'gasto', así que arranca oculto.
        self.forma_pago_buttons['posnet'].pack_forget()

        form_row = self.mov_form_row = ttk.Frame(mov_card)
        form_row.pack(fill=X)

        # Gasto dividido: cuánto salió del cajón; el resto fue transferencia.
        # Cada parte queda como su propio gasto (igual que en Pedidos).
        self.dividido_row = ttk.Frame(mov_card)
        ttk.Label(self.dividido_row, text="De ese total, en efectivo:",
                  font=("Segoe UI", 14)).pack(side=LEFT, padx=(0, 8))
        self.efectivo_parte_entry = ttk.Entry(
            self.dividido_row, font=("Segoe UI", 15), width=12)
        self.efectivo_parte_entry.pack(side=LEFT, padx=(0, 14))
        self.resto_label = ttk.Label(
            self.dividido_row, text="", font=("Segoe UI", 14, "bold"),
            foreground="#566573")
        self.resto_label.pack(side=LEFT)

        self.descripcion_label = ttk.Label(
            form_row, text="Descripción:", font=("Segoe UI", 15))
        self.descripcion_label.grid(row=0, column=0, sticky=W)
        self.descripcion_entry = ttk.Entry(form_row, font=("Segoe UI", 15))
        self.descripcion_entry.grid(row=1, column=0, sticky=EW, padx=(0, 10))

        ttk.Label(form_row, text="Monto:", font=("Segoe UI", 15)).grid(
            row=0, column=1, sticky=W)
        self.monto_entry = ttk.Entry(form_row, font=("Segoe UI", 15), width=15)
        self.monto_entry.grid(row=1, column=1, sticky=EW, padx=(0, 10))
        for e in (self.monto_entry, self.efectivo_parte_entry):
            e.bind('<KeyRelease>', lambda ev: self._actualizar_resto())

        self.agregar_movimiento_button = ttk.Button(
            form_row, text="Agregar", bootstyle="success", width=12)
        self.agregar_movimiento_button.grid(row=1, column=2)

        form_row.columnconfigure(0, weight=1)

        # ===== Tabla de movimientos del día =====
        movimientos_header = ttk.Frame(self)
        movimientos_header.pack(fill=X, pady=(0, 10))

        self.movimientos_title_label = ttk.Label(
            movimientos_header, text="Movimientos de hoy",
            font=("Segoe UI", 18, "bold"))
        self.movimientos_title_label.pack(side=LEFT)

        self.eliminar_movimiento_button = ttk.Button(
            movimientos_header, text="🗑 Eliminar seleccionado",
            bootstyle="danger-outline", width=20)
        self.eliminar_movimiento_button.pack(side=RIGHT)

        self.editar_movimiento_button = ttk.Button(
            movimientos_header, text="✏ Editar seleccionado",
            bootstyle="primary-outline", width=20)
        self.editar_movimiento_button.pack(side=RIGHT, padx=(0, 8))
        ttk.Label(movimientos_header, text="(o doble clic en el movimiento)",
                  font=("Segoe UI", 12), foreground="#566573"
                  ).pack(side=RIGHT, padx=(0, 10))

        table_frame = ttk.Frame(self, bootstyle="light", padding=10)
        table_frame.pack(fill=BOTH, expand=True)

        # Esta tabla era la única de toda la app sin un estilo de letra
        # propio, así que quedaba con el tamaño chico por defecto de ttk
        # en vez de acompañar al resto (11-12pt en todos lados).
        style = ttk.Style()
        style.configure("Caja.Treeview", rowheight=48, font=('Segoe UI', 16))
        style.configure("Caja.Treeview.Heading", font=('Segoe UI', 16, 'bold'))

        columns = ("hora", "tipo", "descripcion", "monto")
        self.tree = ttk.Treeview(
            table_frame, columns=columns, show="headings", height=8,
            style="Caja.Treeview")
        self.tree.heading("hora", text="Hora", anchor=CENTER)
        self.tree.heading("tipo", text="Tipo", anchor=CENTER)
        self.tree.heading("descripcion", text="Descripción", anchor=W)
        self.tree.heading("monto", text="Monto", anchor=E)
        self.tree.column("hora", width=112, anchor=CENTER)
        self.tree.column("tipo", width=179, anchor=CENTER)
        self.tree.column("descripcion", width=448, anchor=W)
        self.tree.column("monto", width=156, anchor=E)

        scrollbar = ttk.Scrollbar(
            table_frame, orient=VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=LEFT, fill=BOTH, expand=True)
        scrollbar.pack(side=RIGHT, fill=Y)

        self.tree.tag_configure('evenrow', background='#ecf0f1')
        self.tree.tag_configure('oddrow', background='white')

    def _resumen_label(self, text, row, col, parent, attr_name):
        ttk.Label(parent, text=text, font=("Segoe UI", 15)).grid(
            row=row, column=col, sticky=W, pady=4)
        label = ttk.Label(parent, text="$0.00", font=("Segoe UI", 16, "bold"))
        label.grid(row=row, column=col + 1, sticky=W, padx=(10, 30))
        setattr(self, attr_name, label)

    def _stat_card(self, parent, title: str, bootstyle: str) -> ttk.Label:
        """Crea una tarjeta chica tipo Reportes (título + número grande) y
        devuelve el label del número para que se pueda actualizar después."""
        card = ttk.Frame(parent, bootstyle="light", padding=15)
        card.pack(side=LEFT, fill=BOTH, expand=True, padx=(0, 10))

        ttk.Label(
            card, text=title, font=("Segoe UI", 13), wraplength=140
        ).pack(anchor=W)
        value_label = ttk.Label(
            card, text="$0.00", font=("Segoe UI", 22, "bold"),
            bootstyle=bootstyle)
        value_label.pack(anchor=W, pady=(6, 0))
        return value_label

    def _select_tipo(self, tipo: str) -> None:
        self.tipo_seleccionado = tipo
        for t, btn in self.tipo_buttons.items():
            btn.configure(bootstyle="primary" if t == tipo else "secondary")

        if tipo in ('gasto', 'cobro'):
            self.forma_pago_row.pack(fill=X, pady=(0, 10), before=self.mov_form_row)
            if tipo == 'cobro':
                self.forma_pago_pregunta_label.configure(
                    text="¿Cómo pagó el cliente?")
                self.forma_pago_buttons['dividido'].pack_forget()
                self.forma_pago_buttons['posnet'].pack(
                    side=LEFT, padx=(0, 5))
                # Un cobro no se divide
                if self.forma_pago_seleccionada == 'dividido':
                    self._select_forma_pago('efectivo')
            else:
                self.forma_pago_pregunta_label.configure(
                    text="¿Cómo se pagó este gasto?")
                self.forma_pago_buttons['posnet'].pack_forget()
                self.forma_pago_buttons['dividido'].pack(
                    side=LEFT, padx=(0, 5))
                # Un gasto no se paga con posnet; si había quedado
                # seleccionado de un cobro anterior, se vuelve a efectivo.
                if self.forma_pago_seleccionada == 'posnet':
                    self._select_forma_pago('efectivo')
        else:
            self.forma_pago_row.pack_forget()
        self._mostrar_dividido()

        # El retiro no necesita descripción (siempre es "Retiro"): solo se
        # pide el monto.
        if tipo == 'retiro':
            self.descripcion_label.grid_remove()
            self.descripcion_entry.grid_remove()
            self.descripcion_entry.delete(0, 'end')
        else:
            self.descripcion_label.grid(row=0, column=0, sticky=W)
            self.descripcion_entry.grid(row=1, column=0, sticky=EW, padx=(0, 10))

    def _select_forma_pago(self, forma: str) -> None:
        self.forma_pago_seleccionada = forma
        for f, btn in self.forma_pago_buttons.items():
            btn.configure(bootstyle="primary" if f == forma else "secondary")
        self._mostrar_dividido()

    def _mostrar_dividido(self) -> None:
        """El campo de "cuánto en efectivo" solo aparece en un gasto dividido."""
        if (self.tipo_seleccionado == 'gasto'
                and self.forma_pago_seleccionada == 'dividido'):
            self.dividido_row.pack(fill=X, pady=(0, 10),
                                   after=self.forma_pago_row)
            self._actualizar_resto()
        else:
            self.dividido_row.pack_forget()

    def _actualizar_resto(self) -> None:
        """Muestra cuánto del gasto queda por transferencia."""
        try:
            total = numero_monto(self.monto_entry.get())
            efectivo = numero_monto(self.efectivo_parte_entry.get() or "0")
        except ValueError:
            self.resto_label.configure(text="")
            return
        resto = total - efectivo
        if resto < 0:
            self.resto_label.configure(
                text="⚠ El efectivo es mayor que el total",
                foreground="#c0392b")
        else:
            self.resto_label.configure(
                text=f"→ por transferencia: ${texto_monto(resto)}",
                foreground="#566573")

    def get_movimiento_data(self) -> dict:
        return {
            'descripcion': self.descripcion_entry.get().strip(),
            'monto': self.monto_entry.get().strip(),
            'tipo': self.tipo_seleccionado,
            'forma_pago': self.forma_pago_seleccionada,
            'efectivo_parte': self.efectivo_parte_entry.get().strip(),
        }

    def clear_movimiento_fields(self) -> None:
        self.descripcion_entry.delete(0, 'end')
        self.monto_entry.delete(0, 'end')
        self.efectivo_parte_entry.delete(0, 'end')
        self.resto_label.configure(text="")
        self.descripcion_entry.focus()

    def load_movimientos(self, movimientos: list) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)

        etiquetas_tipo = {
            'retiro': 'Retiro',
            'bolsillo': 'Bolsillo',
            'ingreso': 'Ingreso',
        }
        etiquetas_forma_pago = {
            'efectivo': 'efectivo', 'transferencia': 'transferencia',
            'posnet': 'posnet',
        }
        for i, mov in enumerate(movimientos):
            hora = str(mov['fecha'])[11:16] if len(str(mov['fecha'])) > 10 else ''
            if mov['tipo'] == 'gasto':
                tipo_texto = f"Gasto ({etiquetas_forma_pago.get(mov['forma_pago'], mov['forma_pago'])})"
            elif mov['tipo'] == 'cobro':
                tipo_texto = f"Cobro ({etiquetas_forma_pago.get(mov['forma_pago'], mov['forma_pago'])})"
            else:
                tipo_texto = etiquetas_tipo.get(mov['tipo'], mov['tipo'])
            self.tree.insert('', 'end', iid=str(mov['id']), values=(
                hora,
                tipo_texto,
                mov['descripcion'],
                f"${float(mov['monto']):.2f}"
            ), tags=('evenrow' if i % 2 == 0 else 'oddrow',))

    def update_fecha(self, fecha: str, es_hoy: bool) -> None:
        """Actualiza la barra de navegación de días y el título de la
        tabla de movimientos según el día que se está viendo."""
        anio, mes, dia = fecha.split('-')
        texto_fecha = f"Hoy ({dia}/{mes})" if es_hoy else f"{dia}/{mes}/{anio}"
        self.fecha_label.configure(text=texto_fecha)
        self.movimientos_title_label.configure(
            text="Movimientos de hoy" if es_hoy else f"Movimientos del {dia}/{mes}/{anio}")

        self.dia_siguiente_button.configure(
            state='disabled' if es_hoy else 'normal')
        if es_hoy:
            self.volver_hoy_button.pack_forget()
        else:
            self.volver_hoy_button.pack(side=LEFT, padx=(15, 0))

    def update_aviso_pendiente(self, fecha_pendiente) -> None:
        """Muestra un aviso si un día anterior quedó sin cerrar la caja
        (solo tiene sentido chequearlo estando en el día de hoy)."""
        if fecha_pendiente:
            anio, mes, dia = fecha_pendiente.split('-')
            self.aviso_pendiente_label.configure(
                text=f"⚠ El día {dia}/{mes}/{anio} quedó sin cerrar la caja.")
            self.aviso_pendiente_frame.pack(
                fill=X, pady=(0, 10), before=self.estado_label)
        else:
            self.aviso_pendiente_frame.pack_forget()

    def update_summary(self, data: dict) -> None:
        # Con el modo dueño bloqueado los montos aparecen tapados.
        abierto = owner_lock.unlocked
        self.label_resultado_dia.configure(
            text=money(data['resultado_dia']),
            bootstyle=("success" if data['resultado_dia'] >= 0 else "danger")
            if abierto else "secondary")
        self.label_total_ventas_dia.configure(text=money(data['total_ventas_dia']))
        self.label_total_gastos_dia.configure(text=money(data['total_gastos_dia']))
        self.fondo_inicial_entry.delete(0, 'end')
        self.fondo_inicial_entry.insert(0, texto_monto(data['fondo_inicial']))
        self.label_ventas_efectivo.configure(text=money(data['ventas_efectivo']))
        self.label_ventas_transferencia.configure(text=money(data['ventas_transferencia']))
        self.label_ventas_posnet.configure(text=money(data['ventas_posnet']))
        self.label_ventas_fiado.configure(text=money(data['ventas_fiado']))
        self.label_total_gastos_efectivo.configure(text=money(data['total_gastos_efectivo']))
        self.label_total_gastos_transferencia.configure(text=money(data['total_gastos_transferencia']))
        self.label_total_retiros.configure(text=money(data['total_retiros']))
        self.label_total_bolsillo.configure(text=money(data['total_bolsillo']))
        self.label_total_ingresos.configure(text=money(data['total_ingresos']))
        self.label_total_cobros.configure(text=money(data['total_cobros']))
        self.label_efectivo_esperado.configure(
            text=money(data['efectivo_esperado']),
            bootstyle=("success" if data['efectivo_esperado'] >= 0 else "danger")
            if abierto else "secondary")

        if data['sin_datos']:
            self.estado_label.configure(
                text="Ese día no se abrió la caja (no hay movimientos guardados). "
                     "Solo lectura.")
        elif data['cerrada']:
            self.estado_label.configure(
                text=f"Caja cerrada. Efectivo contado: ${data['efectivo_contado']:.2f}"
                     + (f" (diferencia: ${data['diferencia']:+.2f}). "
                        "Modo dueño: podés corregirla."
                        if owner_lock.unlocked else ""))
        elif not data['es_hoy']:
            self.estado_label.configure(
                text="Este día quedó sin cerrar. Podés completarlo y cerrarlo desde acá.")
        else:
            self.estado_label.configure(text="")

        estado_edicion = 'disabled' if data['bloqueada'] else 'normal'
        self.fondo_inicial_entry.configure(state=estado_edicion)
        self.guardar_fondo_button.configure(state=estado_edicion)
        self.agregar_movimiento_button.configure(state=estado_edicion)
        self.eliminar_movimiento_button.configure(state=estado_edicion)
        self.cerrar_button.configure(
            state=estado_edicion,
            text=("🔒 Corregir cierre" if owner_lock.unlocked
                  else "🔒 Caja cerrada") if data['cerrada']
            else "🔒 Cerrar Caja")
        self.descripcion_entry.configure(state=estado_edicion)
        self.monto_entry.configure(state=estado_edicion)
        for btn in self.tipo_buttons.values():
            btn.configure(state=estado_edicion)
        for btn in self.forma_pago_buttons.values():
            btn.configure(state=estado_edicion)

    def show_cerrar_dialog(self, efectivo_esperado: float) -> None:
        """Pide el efectivo contado y muestra la diferencia antes de cerrar."""
        dialog = ttk.Toplevel(self)
        dialog.title("Cerrar Caja")
        dialog.geometry("492x379")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()

        dialog.update_idletasks()
        width, height = dialog.winfo_width(), dialog.winfo_height()
        x = (dialog.winfo_screenwidth() // 2) - (width // 2)
        y = (dialog.winfo_screenheight() // 2) - (height // 2)
        dialog.geometry(f'{width}x{height}+{x}+{y}')

        main_frame = ttk.Frame(dialog, padding=20)
        main_frame.pack(fill=BOTH, expand=True)

        ttk.Label(
            main_frame, text="Cerrar Caja", font=("Segoe UI", 20, "bold")
        ).pack(pady=(0, 15))

        # Con el modo dueño bloqueado no se muestra cuánto debería haber:
        # se cuenta el cajón a ciegas y la diferencia la ve el dueño.
        ver_esperado = owner_lock.unlocked
        ttk.Label(
            main_frame,
            text=(f"Efectivo esperado: ${efectivo_esperado:.2f}"
                  if ver_esperado else
                  "Contá el efectivo del cajón y escribilo abajo."),
            font=("Segoe UI", 16)
        ).pack(pady=(0, 15))

        ttk.Label(
            main_frame, text="Efectivo contado:", font=("Segoe UI", 15)
        ).pack(anchor=W, pady=(0, 5))
        contado_entry = ttk.Entry(main_frame, font=("Segoe UI", 16))
        contado_entry.pack(fill=X, pady=(0, 10))
        contado_entry.focus()

        diferencia_label = ttk.Label(
            main_frame, text="", font=("Segoe UI", 16, "bold"))
        diferencia_label.pack(pady=(0, 10))

        def calcular_diferencia(event=None):
            if not ver_esperado:
                return
            try:
                contado = parse_monto(contado_entry.get()) or 0.0
                diferencia = contado - efectivo_esperado
                if abs(diferencia) < 0.01:
                    diferencia_label.configure(text="Cuadra ✓", bootstyle="success")
                elif diferencia > 0:
                    diferencia_label.configure(
                        text=f"Sobran ${diferencia:.2f}", bootstyle="warning")
                else:
                    diferencia_label.configure(
                        text=f"Faltan ${-diferencia:.2f}", bootstyle="danger")
            except ValueError:
                diferencia_label.configure(text="Monto inválido")

        contado_entry.bind('<KeyRelease>', calcular_diferencia)

        button_frame = ttk.Frame(main_frame)
        button_frame.pack(fill=X, pady=(15, 0))

        def confirmar():
            try:
                contado = numero_monto(contado_entry.get())
            except ValueError:
                messagebox.showerror("Error", "Ingresá el efectivo contado")
                return
            if not messagebox.askyesno(
                "Confirmar cierre",
                "Una vez cerrada, solo el dueño puede volver a corregirla.\n"
                "¿Confirmar el cierre?"
            ):
                return
            dialog.destroy()
            if self.caja_controller:
                self.caja_controller.cerrar_caja(contado)

        ttk.Button(
            button_frame, text="Cerrar Caja", bootstyle="danger",
            command=confirmar
        ).pack(side=RIGHT, padx=(5, 0))
        ttk.Button(
            button_frame, text="Cancelar", bootstyle="secondary",
            command=dialog.destroy
        ).pack(side=RIGHT)

    def show_editar_movimiento_dialog(self, movimiento, on_save, on_delete) -> None:
        """Doble clic en un movimiento: permite corregir su descripción,
        monto y (si es un gasto) cómo se pagó, sin tener que borrarlo y
        cargarlo de nuevo. También se puede eliminar directamente desde acá."""
        dialog = ttk.Toplevel(self)
        dialog.title("Editar movimiento")
        dialog.geometry("492x560")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()

        main_frame = ttk.Frame(dialog, padding=20)
        main_frame.pack(fill=BOTH, expand=True)

        ttk.Label(
            main_frame, text="Editar movimiento", font=("Segoe UI", 20, "bold")
        ).pack(pady=(0, 15))

        # El retiro no tiene descripción editable (siempre es "Retiro").
        es_retiro = movimiento['tipo'] == 'retiro'
        descripcion_entry = None
        if not es_retiro:
            ttk.Label(
                main_frame, text="Descripción:", font=("Segoe UI", 15)
            ).pack(anchor=W)
            descripcion_entry = ttk.Entry(
                main_frame, font=("Segoe UI", 15), width=30)
            descripcion_entry.insert(0, movimiento['descripcion'])
            descripcion_entry.pack(fill=X, pady=(0, 10))

        ttk.Label(
            main_frame, text="Monto:", font=("Segoe UI", 15)
        ).pack(anchor=W)
        monto_entry = ttk.Entry(main_frame, font=("Segoe UI", 15))
        monto_entry.insert(0, texto_monto(movimiento['monto']))
        monto_entry.pack(fill=X, pady=(0, 10))

        forma = {'valor': movimiento['forma_pago'] or 'efectivo'}
        if movimiento['tipo'] in ('gasto', 'cobro'):
            pregunta = (
                "¿Cómo pagó el cliente?" if movimiento['tipo'] == 'cobro'
                else "¿Cómo se pagó?")
            ttk.Label(
                main_frame, text=pregunta, font=("Segoe UI", 15)
            ).pack(anchor=W, pady=(0, 5))
            forma_row = ttk.Frame(main_frame)
            forma_row.pack(fill=X, pady=(0, 10))
            forma_buttons = {}

            def elegir_forma(f):
                forma['valor'] = f
                for ff, b in forma_buttons.items():
                    b.configure(bootstyle="primary" if ff == f else "secondary")
                if f == 'dividido':
                    div_row.pack(fill=X, pady=(0, 10), after=forma_row)
                else:
                    div_row.pack_forget()

            # Gasto dividido: cuánto salió en efectivo; el resto, transferencia
            div_row = ttk.Frame(main_frame)
            ttk.Label(div_row, text="En efectivo:",
                      font=("Segoe UI", 14)).pack(side=LEFT, padx=(0, 8))
            efectivo_entry = ttk.Entry(div_row, font=("Segoe UI", 15),
                                       width=12)
            efectivo_entry.pack(side=LEFT, padx=(0, 10))
            ttk.Label(div_row, text="el resto va por transferencia",
                      font=("Segoe UI", 12), foreground="#566573"
                      ).pack(side=LEFT)

            opciones = [('efectivo', 'Efectivo (caja)'),
                        ('transferencia', 'Transferencia')]
            if movimiento['tipo'] == 'cobro':
                opciones.append(('posnet', 'Posnet'))
            else:
                opciones.append(('dividido', 'Dividido'))

            for f, label in opciones:
                btn = ttk.Button(
                    forma_row, text=label, width=15,
                    bootstyle="primary" if f == forma['valor'] else "secondary",
                    command=lambda f=f: elegir_forma(f))
                btn.pack(side=LEFT, padx=(0, 5))
                forma_buttons[f] = btn

        button_frame = ttk.Frame(main_frame)
        button_frame.pack(fill=X, pady=(15, 0))

        def guardar(event=None):
            try:
                monto = numero_monto(monto_entry.get())
                if monto <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Error", "Ingresá un monto válido")
                return
            if descripcion_entry is not None:
                descripcion = descripcion_entry.get().strip() or movimiento['descripcion']
            else:
                descripcion = movimiento['descripcion']
            efectivo = None
            if forma['valor'] == 'dividido':
                try:
                    efectivo = numero_monto(efectivo_entry.get() or "0")
                except ValueError:
                    efectivo = -1
                if efectivo <= 0 or efectivo >= monto:
                    messagebox.showerror(
                        "Error", "Poné cuánto fue en efectivo: tiene que "
                                 "ser más que 0 y menos que el total.")
                    return "break"
            dialog.destroy()
            on_save(movimiento['id'], descripcion, monto, forma['valor'],
                    efectivo)
            return "break"

        def eliminar():
            if on_delete(movimiento['id']):
                dialog.destroy()

        ttk.Button(
            button_frame, text="🗑 Eliminar", bootstyle="danger",
            command=eliminar
        ).pack(side=LEFT)
        ttk.Button(
            button_frame, text="Guardar", bootstyle="success", command=guardar
        ).pack(side=RIGHT, padx=(5, 0))
        ttk.Button(
            button_frame, text="Cancelar", bootstyle="secondary",
            command=dialog.destroy
        ).pack(side=RIGHT)

        if descripcion_entry is not None:
            descripcion_entry.bind('<Return>', guardar)
        monto_entry.bind('<Return>', guardar)

        dialog.update_idletasks()
        width, height = dialog.winfo_width(), dialog.winfo_height()
        x = (dialog.winfo_screenwidth() // 2) - (width // 2)
        y = (dialog.winfo_screenheight() // 2) - (height // 2)
        dialog.geometry(f'{width}x{height}+{x}+{y}')
        if descripcion_entry is not None:
            descripcion_entry.focus()
            descripcion_entry.select_range(0, 'end')
        else:
            monto_entry.focus()
            monto_entry.select_range(0, 'end')
