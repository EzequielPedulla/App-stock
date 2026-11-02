from ..models.product import Product
from ..models.database import Database
from tkinter import messagebox
from .. import sounds
from ..services.validacion_productos import validar_producto
from ..utils import cantidad_numero, texto_monto


def texto_stock(stock) -> str:
    """Stock para dejar en el campo: 12 o 12,5."""
    q = cantidad_numero(stock)
    return str(q).replace('.', ',')


class ProductController:
    def __init__(self, product_form, product_list):
        self.product_form = product_form
        self.product_list = product_list
        self.db = Database()
        self.selected_product = None

        # Configurar eventos
        self.product_form.save_button.configure(command=self.save_product)
        self.product_form.edit_button.configure(command=self.start_edit)
        self.product_form.delete_button.configure(command=self.delete_product)
        self.product_list.tabla.bind(
            '<<TreeviewSelect>>', self.on_select_product)
        self.product_list.tabla.bind(
            '<Delete>', lambda e: self.delete_product())
        self.product_list.tabla.bind(
            '<Double-1>', self.on_double_click_product)

        # Cargar productos
        self.load_products()
        self.product_form.set_action_buttons_state("disabled")

    def save_product(self):
        try:
            data = self.product_form.get_product_data()
            is_editing = bool(
                self.selected_product and self.product_form.editing_mode)

            # Validar todos los campos y marcar los que estén mal
            limpio, errores = validar_producto(
                data['barcode'], data['name'], data['price'], data['stock'],
                editando=is_editing, unidad=data.get('unidad', 'u'))

            # Un producto viejo puede tener un código que hoy no pasaría la
            # validación: si no se lo toca, no se le reclama.
            if (is_editing and
                    data['barcode'].strip() == self.selected_product.barcode):
                errores.pop('barcode', None)
                limpio['barcode'] = self.selected_product.barcode

            # Verificar si el código de barras ya existe. Al agregar un
            # producto nuevo siempre hay que chequearlo; al editar, solo si
            # se cambió el código (si no, encontraría el propio producto).
            if 'barcode' not in errores:
                barcode_changed = (
                    not is_editing
                    or limpio['barcode'] != self.selected_product.barcode)
                if barcode_changed and self.db.get_product_by_barcode(
                        limpio['barcode']):
                    errores['barcode'] = (
                        "Ya existe un producto con ese código de barras.")

            if errores:
                self.product_form.mostrar_errores(errores)
                sounds.alerta()
                return

            product = Product(
                barcode=limpio['barcode'],
                name=limpio['name'].upper(),
                price=limpio['price'],
                stock=limpio['stock'],
                id=self.selected_product.id if is_editing else None,
                unidad=limpio['unidad']
            )

            # Guardar o actualizar
            if is_editing:
                self.db.update_product(product)
            else:
                self.db.add_product(product)

            # Limpiar y recargar
            self.product_form.clear_fields()
            self.selected_product = None
            self.load_products()
            self.product_form.set_action_buttons_state("disabled")
            sounds.ok()

        except Exception as e:
            messagebox.showerror("Error", str(e))

    def load_products(self):
        products = self.db.get_all_products()
        self.product_list.load_products(products)
        self.product_form.set_action_buttons_state("disabled")

    def on_select_product(self, event):
        selected_items = self.product_list.tabla.selection()
        if not selected_items:
            self.selected_product = None
            self.product_form.set_action_buttons_state("disabled")
            return

        # El iid de la fila es el código de barras (como texto, con sus ceros)
        barcode = selected_items[0]
        self.selected_product = self.db.get_product_by_barcode(barcode)

        # Habilitar los botones si hay un producto seleccionado
        if self.selected_product:
            self.product_form.set_action_buttons_state("normal")
        else:
            self.product_form.set_action_buttons_state("disabled")

    def on_double_click_product(self, event) -> None:
        """Doble clic en una fila pasa directo a modo edición."""
        item_id = self.product_list.tabla.identify('item', event.x, event.y)
        if not item_id:
            return
        self.product_list.tabla.selection_set(item_id)
        self.on_select_product(event)
        if self.selected_product:
            self.start_edit()

    def start_edit(self):
        if not self.selected_product:
            messagebox.showerror(
                "Error", "Seleccioná un producto para editar")
            return

        try:
            # Cargar datos en el formulario
            self.product_form.clear_fields()  # Limpiar campos primero

            # Insertar los datos del producto seleccionado
            self.product_form.barcode_entry.insert(
                0, self.selected_product.barcode)
            self.product_form.name_entry.insert(0, self.selected_product.name)
            self.product_form.price_entry.insert(
                0, texto_monto(self.selected_product.price))
            self.product_form.stock_entry.insert(
                0, texto_stock(self.selected_product.stock))
            self.product_form.set_unidad(self.selected_product.unidad)

            # Cambiar a modo edición
            self.product_form.set_editing_mode(True)
        except Exception as e:
            messagebox.showerror(
                "Error", f"Error al iniciar la edición: {str(e)}")
            self.product_form.clear_fields()
            self.product_form.set_editing_mode(False)

    def delete_product(self):
        if not self.selected_product:
            messagebox.showerror("Error", "Seleccioná un producto")
            return

        try:
            if messagebox.askyesno("Confirmar", f"¿Está seguro de eliminar el producto {self.selected_product.name}?"):
                borrado = self.db.delete_product(self.selected_product.id)
                if not borrado:
                    messagebox.showinfo(
                        "Producto archivado",
                        "Este producto ya tiene ventas, así que no se puede "
                        "borrar del todo sin perder el historial.\n\n"
                        "Se sacó de la lista y de las ventas; las ventas "
                        "anteriores y los reportes siguen igual.")
                self.selected_product = None
                self.product_form.clear_fields()
                self.load_products()
                self.product_form.set_action_buttons_state("disabled")
        except Exception as e:
            messagebox.showerror(
                "Error", f"Error al eliminar el producto: {str(e)}")

    def cancel_edit(self):
        self.product_form.clear_fields()
        self.product_form.set_action_buttons_state("disabled")
