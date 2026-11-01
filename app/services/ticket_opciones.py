"""Qué sale en el ticket de venta: cada negocio elige su encabezado, su
mensaje final y qué datos mostrar. Se guarda en la tabla config."""
import json

CLAVE = 'ticket_opciones'

# Valores por defecto: sin nombre de negocio (cada uno pone el suyo)
DEFAULTS = {
    'negocio': "",                 # título grande de arriba
    'linea_extra': "",             # dirección, teléfono, CUIT...
    'mostrar_titulo': True,        # la leyenda "Ticket de venta"
    'mostrar_fecha': True,
    'mostrar_pago': True,
    'mostrar_precio_unitario': True,
    'mostrar_pagado_vuelto': True,
    'pie': "¡Gracias por su compra!",
    'mostrar_generado': False,     # "Generado: fecha y hora"
}

MAX_TEXTO = 60


def completar(opciones: dict = None) -> dict:
    """Las opciones dadas sobre los valores por defecto (ignora claves
    desconocidas y arregla tipos raros)."""
    res = dict(DEFAULTS)
    for clave, valor in (opciones or {}).items():
        if clave not in DEFAULTS:
            continue
        if isinstance(DEFAULTS[clave], bool):
            res[clave] = bool(valor)
        else:
            res[clave] = str(valor).strip()[:MAX_TEXTO]
    return res


def cargar(db) -> dict:
    try:
        guardado = json.loads(db.get_config(CLAVE) or '{}')
    except ValueError:
        guardado = {}
    return completar(guardado if isinstance(guardado, dict) else {})


def guardar(db, opciones: dict) -> None:
    db.set_config(CLAVE, json.dumps(completar(opciones), ensure_ascii=False))
