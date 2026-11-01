"""Diálogo para elegir qué sale en el ticket de venta."""

import os

import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from tkinter import messagebox

from ..models.database import Database
from ..services import ticket_opciones
from ..services.export_service import ExportService
from .cliente_dialogs import _centrar

_CHECKS = (
    ('mostrar_titulo', 'La leyenda "Ticket de venta"'),
    ('mostrar_fecha', "Fecha y hora de la venta"),
    ('mostrar_pago', "Forma de pago"),
    ('mostrar_precio_unitario', "Precio de cada unidad"),
    ('mostrar_pagado_vuelto', "Cuánto pagó y el vuelto"),
    ('mostrar_generado', 'Línea "Generado: fecha y hora"'),
)

_EJEMPLO = [
    {'producto': "GASEOSA COLA 2.25L", 'cantidad': 2, 'precio': 3200.0,
     'subtotal': 6400.0},
    {'producto': "GALLETITAS", 'cantidad': 1, 'precio': 1800.0,
     'subtotal': 1800.0},
]


def show_ticket_dialog(parent) -> None:
    db = Database()
    actuales = ticket_opciones.cargar(db)

    dialog = ttk.Toplevel(parent)
    dialog.title("Personalizar ticket")
    dialog.geometry("640x700")
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.grab_set()

    main = ttk.Frame(dialog, padding=25)
    main.pack(fill=BOTH, expand=True)
    ttk.Label(main, text="🎫 Qué sale en el ticket",
              font=("Segoe UI", 20, "bold")).pack(anchor=W, pady=(0, 10))

    textos = {}

    def campo(clave, titulo, ayuda):
        ttk.Label(main, text=titulo, font=("Segoe UI", 15, "bold")
                  ).pack(anchor=W, pady=(6, 0))
        e = ttk.Entry(main, font=("Segoe UI", 16))
        e.insert(0, actuales[clave])
        e.pack(fill=X, ipady=3)
        ttk.Label(main, text=ayuda, font=("Segoe UI", 12),
                  foreground="#7b8794").pack(anchor=W)
        textos[clave] = e

    campo('negocio', "Nombre del negocio (arriba, en grande)",
          "Dejalo vacío si no querés ningún nombre arriba.")
    campo('linea_extra', "Línea extra (dirección, teléfono...)",
          "Opcional. Sale chica, debajo del nombre.")
    campo('pie', "Mensaje del final",
          'Ej: "¡Gracias por su compra!". Vacío = sin mensaje.')

    checks = {}
    ttk.Label(main, text="Mostrar en el ticket", font=("Segoe UI", 15, "bold")
              ).pack(anchor=W, pady=(12, 2))
    for clave, texto in _CHECKS:
        var = ttk.BooleanVar(value=actuales[clave])
        ttk.Checkbutton(main, text=texto, variable=var).pack(anchor=W, pady=1)
        checks[clave] = var

    def leer() -> dict:
        op = {c: e.get() for c, e in textos.items()}
        op.update({c: v.get() for c, v in checks.items()})
        return ticket_opciones.completar(op)

    def ver_ejemplo():
        try:
            ruta = ExportService().export_sale_ticket_to_pdf(
                0, "01/01/2026 10:30", "efectivo", 8200.0, 10000.0, 1800.0,
                _EJEMPLO, leer())
            os.startfile(ruta)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo mostrar el ejemplo:\n{e}")

    def guardar(event=None):
        ticket_opciones.guardar(db, leer())
        dialog.destroy()

    botones = ttk.Frame(main)
    botones.pack(side=BOTTOM, fill=X)
    ttk.Button(botones, text="Guardar", bootstyle="success",
               command=guardar).pack(side=RIGHT, padx=(8, 0))
    ttk.Button(botones, text="Cancelar", bootstyle="secondary",
               command=dialog.destroy).pack(side=RIGHT)
    ttk.Button(botones, text="👁 Ver ejemplo", bootstyle="info-outline",
               command=ver_ejemplo).pack(side=LEFT)
    dialog.bind('<Escape>', lambda e: dialog.destroy())
    _centrar(dialog)
