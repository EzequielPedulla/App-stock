import ttkbootstrap as ttk


class ProductForm(ttk.Frame):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        self.pack(fill="x", pady=(0, 20))
        self._create_widgets()
        self.editing_mode = False

    def _create_widgets(self):
        # Título del formulario
        self.title_label = ttk.Label(self, text="Agregar Producto",
                                     font=("Segoe UI", 22, "bold"))
        self.title_label.grid(row=0, column=0, columnspan=4,
                              pady=(0, 8), sticky='w')

        # Dos campos por fila (código y nombre / precio y stock): así el
        # formulario ocupa poco alto y la lista de productos queda a la
        # vista, también en monitores chicos.
        self.columnconfigure(1, weight=3)
        self.columnconfigure(3, weight=2)

        # Cada campo: etiqueta, entrada grande y, debajo, el texto de error
        # (reservado siempre, así el formulario no "salta" al validar).
        self._errores = {}
        self.barcode_entry = self._campo(
            1, 0, "Código de barras", "Escaneá o escribí el código")
        self.name_entry = self._campo(
            1, 2, "Nombre", "Ej: GASEOSA COLA 2.25L")
        self.price_entry = self._campo(
            3, 0, "Precio ($)", "Ej: 1500 o 1500,50",
            filtro=lambda t: all(c in "0123456789.,$ " for c in t))
        self.stock_entry = self._campo(
            3, 2, "Stock (opcional)", "Cantidad en el local, ej: 12",
            filtro=lambda t: all(c in "-0123456789,." for c in t))

        # Se vende por unidad o por kilo (en kilo el precio es por kg y en
        # Ventas se carga el peso o el monto en pesos)
        ttk.Label(self, text="Se vende por", font=("Segoe UI", 15, "bold")
                  ).grid(row=5, column=0, sticky='w', pady=(4, 0))
        self.unidad_combo = ttk.Combobox(
            self, values=["Unidad", "Kilo (precio por kg)"],
            state="readonly", font=("Segoe UI", 15))
        self.unidad_combo.set("Unidad")
        self.unidad_combo.grid(row=5, column=1, padx=(12, 0), pady=(4, 0),
                               sticky='ew')
        self.unidad_combo.bind('<<ComboboxSelected>>', self._on_unidad)
        self.unidad_ayuda = ttk.Label(
            self, text="", font=("Segoe UI", 12), foreground="#7b8794")
        self.unidad_ayuda.grid(row=5, column=2, columnspan=2, sticky='w',
                               padx=(24, 0), pady=(4, 0))

        # Frame para los botones
        frame_botones = ttk.Frame(self)
        frame_botones.grid(row=6, column=0, columnspan=4, pady=(8, 0),
                           sticky='e')

        self.edit_button = ttk.Button(frame_botones, text="Editar",
                                      bootstyle="warning", width=15, state="enabled")
        self.edit_button.pack(side='left', padx=5)

        self.delete_button = ttk.Button(frame_botones, text="Eliminar",
                                        bootstyle="danger", width=15, state="enabled")
        self.delete_button.pack(side='left', padx=5)

        self.save_button = ttk.Button(frame_botones, text="Guardar",
                                      bootstyle="primary", width=15)
        self.save_button.pack(side='left')

        self.cancel_button = ttk.Button(frame_botones, text="Cancelar",
                                        bootstyle="secondary", width=15,
                                        command=self.cancel_edit)
        self.cancel_button.pack(side='left', padx=5)
        self.cancel_button.pack_forget()  # Inicialmente oculto

        # Enter en cualquier campo guarda, igual que tocar "Guardar".
        # Atado a cada Entry (no bind_all) para no pisar el atajo de
        # Enter que ya tiene la pantalla de Ventas.
        for entry in (self.barcode_entry, self.name_entry,
                      self.price_entry, self.stock_entry):
            entry.bind('<Return>', lambda e: self.save_button.invoke())

    def _campo(self, fila, columna, titulo, ayuda, filtro=None):
        """Crea un campo: etiqueta, entrada grande y, debajo, el mensaje de
        ayuda (que se vuelve el error en rojo si el dato está mal)."""
        ttk.Label(self, text=titulo, font=("Segoe UI", 15, "bold")
                  ).grid(row=fila, column=columna, sticky='w', pady=(4, 0),
                         padx=(0 if columna == 0 else 24, 0))
        entry = ttk.Entry(self, font=("Segoe UI", 17))
        entry.grid(row=fila, column=columna + 1, padx=(12, 0), pady=(4, 0),
                   ipady=3, sticky='ew')
        error = ttk.Label(self, text=ayuda, font=("Segoe UI", 12),
                          foreground="#7b8794")
        error.grid(row=fila + 1, column=columna + 1, padx=(14, 0),
                   sticky='w')
        self._errores[entry] = (error, ayuda)
        if filtro:
            # Solo deja escribir lo que tiene sentido en el campo
            entry.configure(validate='key', validatecommand=(
                self.register(lambda t, f=filtro: f(t)), '%P'))
        # Al escribir se saca el rojo del campo
        entry.bind('<KeyRelease>', lambda e, en=entry: self._limpiar_error(en),
                   add='+')
        return entry

    def _limpiar_error(self, entry) -> None:
        label, ayuda = self._errores[entry]
        entry.configure(bootstyle="default")
        label.configure(text=ayuda, foreground="#7b8794")

    def mostrar_errores(self, errores: dict) -> None:
        """Marca en rojo cada campo con error y escribe qué está mal; deja
        el cursor en el primero. `errores`: barcode/name/price/stock -> texto."""
        campos = {'barcode': self.barcode_entry, 'name': self.name_entry,
                  'price': self.price_entry, 'stock': self.stock_entry}
        primero = None
        for entry in campos.values():
            self._limpiar_error(entry)
        for clave, entry in campos.items():
            if clave in errores:
                label, _ = self._errores[entry]
                entry.configure(bootstyle="danger")
                label.configure(text="⚠ " + errores[clave],
                                foreground="#c0392b")
                primero = primero or entry
        if primero:
            primero.focus_set()
            primero.select_range(0, 'end')

    def limpiar_errores(self) -> None:
        for entry in self._errores:
            self._limpiar_error(entry)

    def _on_unidad(self, event=None) -> None:
        por_kilo = self.get_unidad() == 'kg'
        self.unidad_ayuda.configure(
            text="El precio es por kilo y el stock en kilos." if por_kilo
            else "")

    def get_unidad(self) -> str:
        return 'kg' if self.unidad_combo.get().startswith("Kilo") else 'u'

    def set_unidad(self, unidad: str) -> None:
        self.unidad_combo.set(
            "Kilo (precio por kg)" if unidad == 'kg' else "Unidad")
        self._on_unidad()

    def get_product_data(self):
        return {
            'barcode': self.barcode_entry.get(),
            'name': self.name_entry.get().upper(),
            'price': self.price_entry.get(),
            'stock': self.stock_entry.get(),
            'unidad': self.get_unidad()
        }

    def clear_fields(self):
        self.barcode_entry.delete(0, 'end')
        self.name_entry.delete(0, 'end')
        self.price_entry.delete(0, 'end')
        self.stock_entry.delete(0, 'end')
        self.set_unidad('u')
        self.set_editing_mode(False)
        self.set_action_buttons_state("disabled")
        self.limpiar_errores()
        # Asegurar que esté habilitado al limpiar
        self.barcode_entry.configure(state='normal')

    def set_editing_mode(self, editing):
        self.editing_mode = editing
        if editing:
            self.title_label.config(text="Editar Producto")
            self.save_button.configure(text="Guardar Cambios")
            self.cancel_button.pack(side='left', padx=5)
        else:
            self.title_label.config(text="Agregar Producto")
            self.save_button.configure(text="Guardar")
            self.cancel_button.pack_forget()

    def set_action_buttons_state(self, state: str) -> None:
        """Configura el estado de los botones de acción.

        Args:
            state: El estado de los botones ("normal" o "disabled").
        """
        button_state = "normal" if state == "normal" else "disabled"
        self.edit_button.configure(state=button_state)
        self.delete_button.configure(state=button_state)

    def cancel_edit(self):
        self.clear_fields()
        self.set_action_buttons_state("disabled")
