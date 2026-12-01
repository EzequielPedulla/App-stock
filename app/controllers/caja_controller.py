"""Controlador para el módulo de caja (cierre de caja diario)."""

from typing import Any
from datetime import datetime, timedelta
from tkinter import messagebox
from ..utils import numero_monto
from ..security import owner_lock

from ..models.database import Database


class CajaController:
    """Controlador para gestionar el cierre de caja del día."""

    def __init__(self, caja_form: Any) -> None:
        self.caja_form = caja_form
        self.caja_form.caja_controller = self
        self.db = Database()
        self.sesion = None
        self.fecha_actual = self._hoy()
        self._fecha_pendiente = None
        self._connect_events()
        self.refresh()

    def _connect_events(self) -> None:
        self.caja_form.guardar_fondo_button.configure(
            command=self.guardar_fondo_inicial)
        self.caja_form.agregar_movimiento_button.configure(
            command=self.agregar_movimiento)
        self.caja_form.cerrar_button.configure(command=self.abrir_cierre)
        self.caja_form.tree.bind(
            '<Delete>', lambda e: self.eliminar_movimiento())
        self.caja_form.eliminar_movimiento_button.configure(
            command=self.eliminar_movimiento)
        self.caja_form.tree.bind(
            '<Double-1>', lambda e: self.editar_movimiento_seleccionado())
        self.caja_form.editar_movimiento_button.configure(
            command=lambda: self.editar_movimiento_seleccionado(avisar=True))
        self.caja_form.dia_anterior_button.configure(
            command=self.ir_dia_anterior)
        self.caja_form.dia_siguiente_button.configure(
            command=self.ir_dia_siguiente)
        self.caja_form.volver_hoy_button.configure(
            command=self.volver_a_hoy)
        self.caja_form.ir_a_pendiente_button.configure(
            command=self.ir_a_dia_pendiente)

    def _hoy(self) -> str:
        return datetime.now().strftime('%Y-%m-%d')

    def ir_dia_anterior(self) -> None:
        fecha = datetime.strptime(self.fecha_actual, '%Y-%m-%d')
        self.fecha_actual = (fecha - timedelta(days=1)).strftime('%Y-%m-%d')
        self.refresh()

    def ir_dia_siguiente(self) -> None:
        if self.fecha_actual >= self._hoy():
            return
        fecha = datetime.strptime(self.fecha_actual, '%Y-%m-%d')
        self.fecha_actual = (fecha + timedelta(days=1)).strftime('%Y-%m-%d')
        self.refresh()

    def volver_a_hoy(self) -> None:
        self.fecha_actual = self._hoy()
        self.refresh()

    def ir_a_dia_pendiente(self) -> None:
        if self._fecha_pendiente:
            self.fecha_actual = self._fecha_pendiente
            self.refresh()

    def refresh(self) -> None:
        """Carga (o crea) la sesión de caja del día que se está viendo y
        actualiza la pantalla. Un día se puede editar mientras su caja
        siga sin cerrar (sea hoy o un día anterior que se olvidaron de
        cerrar); una vez cerrada queda fija. Los días que nunca se
        abrieron se muestran en modo solo lectura (pero igual con las
        ventas reales de ese día, que sí quedaron registradas)."""
        fecha = self.fecha_actual
        es_hoy = (fecha == self._hoy())
        sesion = self.db.get_caja_sesion_by_fecha(fecha)

        if sesion is None and es_hoy:
            # Nueva sesión: el fondo inicial arranca con lo que se contó al
            # cerrar el día anterior (si hay), si no en $0.
            anterior = self.db.get_last_caja_sesion()
            fondo_inicial = 0.0
            if anterior and anterior['efectivo_contado'] is not None:
                fondo_inicial = float(anterior['efectivo_contado'])
            self.db.create_caja_sesion(fecha, fondo_inicial)
            sesion = self.db.get_caja_sesion_by_fecha(fecha)

        self.sesion = sesion
        self._actualizar_pantalla()

    def _totales_movimientos(self, movimientos: list) -> dict:
        """Suma los movimientos del día, separando los gastos y cobros
        según cómo se pagaron: solo lo que es en efectivo mueve la caja
        física, lo pagado/cobrado por transferencia (o posnet, para
        cobros) no la toca. El ingreso es plata que el dueño mete a la
        caja sin que sea una venta (ej. para tener cambio). El cobro es
        cuando un cliente paga una venta que había quedado fiada."""
        gastos_efectivo = sum(
            float(m['monto']) for m in movimientos
            if m['tipo'] == 'gasto' and m['forma_pago'] == 'efectivo')
        gastos_transferencia = sum(
            float(m['monto']) for m in movimientos
            if m['tipo'] == 'gasto' and m['forma_pago'] == 'transferencia')
        total_retiros = sum(
            float(m['monto']) for m in movimientos if m['tipo'] == 'retiro')
        total_bolsillo = sum(
            float(m['monto']) for m in movimientos if m['tipo'] == 'bolsillo')
        total_ingresos = sum(
            float(m['monto']) for m in movimientos if m['tipo'] == 'ingreso')
        cobros_efectivo = sum(
            float(m['monto']) for m in movimientos
            if m['tipo'] == 'cobro' and m['forma_pago'] == 'efectivo')
        cobros_transferencia = sum(
            float(m['monto']) for m in movimientos
            if m['tipo'] == 'cobro' and m['forma_pago'] == 'transferencia')
        cobros_posnet = sum(
            float(m['monto']) for m in movimientos
            if m['tipo'] == 'cobro' and m['forma_pago'] == 'posnet')
        total_cobros = cobros_efectivo + cobros_transferencia + cobros_posnet
        return {
            'gastos_efectivo': gastos_efectivo,
            'gastos_transferencia': gastos_transferencia,
            'total_retiros': total_retiros,
            'total_bolsillo': total_bolsillo,
            'total_ingresos': total_ingresos,
            'cobros_efectivo': cobros_efectivo,
            'cobros_transferencia': cobros_transferencia,
            'cobros_posnet': cobros_posnet,
            'total_cobros': total_cobros,
        }

    def _calcular_efectivo_esperado(self, sesion, movimientos, ventas) -> float:
        totales = self._totales_movimientos(movimientos)
        return (float(sesion['fondo_inicial']) + ventas['efectivo']
                + totales['total_ingresos'] + totales['cobros_efectivo']
                - totales['gastos_efectivo'] - totales['total_retiros'])

    def _calcular_resultado_dia(self, movimientos, ventas) -> float:
        """Cuánto se ganó hoy en limpio: todo lo vendido y cobrado (no
        cuenta fiado sin cobrar todavía) más lo que se cobró hoy de ventas
        que habían quedado fiadas antes, menos los gastos del negocio.
        El pago de bolsillo del dueño SÍ es un gasto (algo que el negocio
        pagó, solo que con plata del dueño y no del cajón en ese momento),
        así que resta. El retiro no resta: es el dueño sacando de la caja
        plata que el negocio ya ganó (no es un gasto, solo mueve esa
        ganancia a su bolsillo)."""
        totales = self._totales_movimientos(movimientos)
        total_vendido = (
            ventas['efectivo'] + ventas['transferencia'] + ventas['posnet']
            + totales['total_cobros'])
        total_egresos = (
            totales['gastos_efectivo'] + totales['gastos_transferencia']
            + totales['total_bolsillo'])
        return total_vendido - total_egresos

    def _actualizar_pantalla(self) -> None:
        fecha = self.fecha_actual
        es_hoy = (fecha == self._hoy())
        sesion = self.sesion

        # Un día pasado en el que nunca se abrió la caja no tiene sesión
        # guardada: se arma una "vacía" solo para mostrar en pantalla (no
        # se guarda nada), pero las ventas de ese día sí son reales.
        if sesion is not None:
            movimientos = self.db.get_caja_movimientos(sesion['id'])
            fondo_inicial = float(sesion['fondo_inicial'])
            cerrada = bool(sesion['cerrada'])
            efectivo_contado = (
                float(sesion['efectivo_contado'])
                if sesion['efectivo_contado'] is not None else 0.0)
        else:
            movimientos = []
            fondo_inicial = 0.0
            cerrada = False
            efectivo_contado = 0.0

        ventas = self.db.get_ventas_totales_por_metodo(fecha)
        totales = self._totales_movimientos(movimientos)

        efectivo_esperado = self._calcular_efectivo_esperado(
            {'fondo_inicial': fondo_inicial}, movimientos, ventas)
        resultado_dia = self._calcular_resultado_dia(movimientos, ventas)
        total_ventas_dia = (
            ventas['efectivo'] + ventas['transferencia'] + ventas['posnet']
            + totales['total_cobros'])
        # El pago de bolsillo del dueño también es un gasto del negocio
        # (no sale del cajón, pero igual se pagó): cuenta en el total.
        total_gastos_dia = (
            totales['gastos_efectivo'] + totales['gastos_transferencia']
            + totales['total_bolsillo'])

        # Un día sin sesión (nunca se abrió la caja ese día) o ya cerrado
        # queda como consulta. Un día abierto (hoy, o uno anterior que
        # quedó sin cerrar) se puede seguir editando. Con el modo dueño
        # activo también se puede corregir una caja ya cerrada.
        bloqueada = (cerrada and not owner_lock.unlocked) or sesion is None

        # Si hoy hay un día anterior que quedó sin cerrar, se avisa para
        # que lo puedan terminar (si no, el fondo inicial de hoy no
        # arrastra bien el efectivo contado de ese día).
        pendiente = (
            self.db.get_caja_sesion_abierta_anterior(fecha) if es_hoy else None)
        self._fecha_pendiente = pendiente['fecha'] if pendiente else None

        self.caja_form.update_fecha(fecha, es_hoy)
        self.caja_form.update_aviso_pendiente(self._fecha_pendiente)
        self.caja_form.load_movimientos(movimientos)
        self.caja_form.update_summary({
            'resultado_dia': resultado_dia,
            'total_ventas_dia': total_ventas_dia,
            'total_gastos_dia': total_gastos_dia,
            'fondo_inicial': fondo_inicial,
            'ventas_efectivo': ventas['efectivo'],
            'ventas_transferencia': ventas['transferencia'],
            'ventas_posnet': ventas['posnet'],
            'ventas_fiado': ventas['fiado'],
            'total_gastos_efectivo': totales['gastos_efectivo'],
            'total_gastos_transferencia': totales['gastos_transferencia'],
            'total_retiros': totales['total_retiros'],
            'total_bolsillo': totales['total_bolsillo'],
            'total_ingresos': totales['total_ingresos'],
            'total_cobros': totales['total_cobros'],
            'efectivo_esperado': efectivo_esperado,
            'cerrada': cerrada,
            'bloqueada': bloqueada,
            'es_hoy': es_hoy,
            'sin_datos': sesion is None,
            'efectivo_contado': efectivo_contado,
            'diferencia': efectivo_contado - efectivo_esperado,
        })

    def _puede_editar(self) -> bool:
        if self.sesion is None:
            return False
        # Una caja cerrada solo la puede corregir el dueño
        return not bool(self.sesion['cerrada']) or owner_lock.unlocked

    def guardar_fondo_inicial(self) -> None:
        if not self._puede_editar():
            return
        try:
            monto = numero_monto(self.caja_form.fondo_inicial_entry.get())
        except ValueError:
            messagebox.showerror("Error", "Ingresá un monto válido")
            self.refresh()
            return
        self.db.update_caja_fondo_inicial(self.sesion['id'], monto)
        self.refresh()

    def agregar_movimiento(self) -> None:
        if not self._puede_editar():
            return
        data = self.caja_form.get_movimiento_data()

        descripcion = data['descripcion']
        if data['tipo'] == 'retiro':
            # El retiro no pide descripción en el formulario (el campo ni
            # se muestra): siempre queda como "Retiro".
            descripcion = 'Retiro'
        elif not descripcion:
            if data['tipo'] == 'ingreso':
                descripcion = 'Ingreso'
            elif data['tipo'] == 'cobro':
                descripcion = 'Cobro de fiado'
            else:
                messagebox.showerror("Error", "Ingresá una descripción")
                return
        try:
            monto = numero_monto(data['monto'])
            if monto <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Ingresá un monto válido")
            return

        # Gasto dividido: una parte en efectivo y el resto por transferencia;
        # cada parte queda como su propio gasto (igual que en Pedidos).
        if data['tipo'] == 'gasto' and data['forma_pago'] == 'dividido':
            try:
                efectivo = numero_monto(data.get('efectivo_parte') or "0")
            except ValueError:
                efectivo = -1
            if efectivo <= 0 or efectivo >= monto:
                messagebox.showerror(
                    "Error", "Poné cuánto se pagó en efectivo: tiene que ser "
                             "más que 0 y menos que el total. El resto se "
                             "anota como transferencia.")
                return
            self.db.add_caja_movimiento(
                self.sesion['id'], 'gasto', descripcion, efectivo, 'efectivo')
            self.db.add_caja_movimiento(
                self.sesion['id'], 'gasto', descripcion,
                round(monto - efectivo, 2), 'transferencia')
            self.caja_form.clear_movimiento_fields()
            self.refresh()
            return

        # La forma de pago aplica a gastos y cobros (retiro y bolsillo
        # siempre son "no efectivo desde la caja" o "efectivo",
        # respectivamente, por definición; el ingreso también queda fijo
        # en efectivo, es plata que el dueño mete a la caja física).
        forma_pago = (
            data['forma_pago'] if data['tipo'] in ('gasto', 'cobro')
            else 'efectivo')

        self.db.add_caja_movimiento(
            self.sesion['id'], data['tipo'], descripcion, monto, forma_pago)
        self.caja_form.clear_movimiento_fields()
        self.refresh()

    def editar_movimiento_seleccionado(self, avisar: bool = False) -> None:
        if not self._puede_editar():
            return
        selected = self.caja_form.tree.selection()
        if not selected:
            if avisar:
                messagebox.showinfo(
                    "Editar", "Primero tocá el gasto que querés modificar "
                              "en la lista.")
            return
        movimiento_id = int(selected[0])
        movimientos = self.db.get_caja_movimientos(self.sesion['id'])
        movimiento = next(
            (m for m in movimientos if m['id'] == movimiento_id), None)
        if movimiento is None:
            return
        self.caja_form.show_editar_movimiento_dialog(
            movimiento, self._guardar_edicion_movimiento,
            self._eliminar_movimiento_por_id)

    def _guardar_edicion_movimiento(
            self, movimiento_id: int, descripcion: str, monto: float,
            forma_pago: str, efectivo: float = None) -> None:
        if forma_pago == 'dividido':
            # Este movimiento queda con la parte en efectivo y el resto se
            # anota como otro gasto por transferencia (igual que al cargarlo).
            self.db.update_caja_movimiento(
                movimiento_id, descripcion, efectivo, 'efectivo')
            self.db.add_caja_movimiento(
                self.sesion['id'], 'gasto', descripcion,
                round(monto - efectivo, 2), 'transferencia')
        else:
            self.db.update_caja_movimiento(
                movimiento_id, descripcion, monto, forma_pago)
        self.refresh()

    def eliminar_movimiento(self) -> None:
        if not self._puede_editar():
            return
        selected = self.caja_form.tree.selection()
        if not selected:
            return
        self._eliminar_movimiento_por_id(int(selected[0]))

    def _eliminar_movimiento_por_id(self, movimiento_id: int) -> bool:
        """Borra un movimiento tras confirmar. Devuelve True si se borró,
        para que quien llama (la tabla o el diálogo de edición) sepa si
        debe cerrarse/refrescar."""
        if not messagebox.askyesno(
                "Confirmar", "¿Eliminar este movimiento?"):
            return False
        self.db.delete_caja_movimiento(movimiento_id)
        self.refresh()
        return True

    def abrir_cierre(self) -> None:
        if not self._puede_editar():
            return
        self.caja_form.show_cerrar_dialog(self._efectivo_esperado_actual())

    def _efectivo_esperado_actual(self) -> float:
        movimientos = self.db.get_caja_movimientos(self.sesion['id'])
        ventas = self.db.get_ventas_totales_por_metodo(self.sesion['fecha'])
        return self._calcular_efectivo_esperado(self.sesion, movimientos, ventas)

    def cerrar_caja(self, efectivo_contado: float) -> None:
        self.db.cerrar_caja_sesion(self.sesion['id'], efectivo_contado)
        self.refresh()
