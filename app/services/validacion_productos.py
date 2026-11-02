"""Validación de los datos de un producto (formulario de Productos).

Es lógica pura, sin pantalla: devuelve los datos ya limpios o un texto de
error por cada campo, para que el formulario marque exactamente cuál está
mal y por qué."""
import re

from ..utils import parse_monto

MAX_CODIGO = 20
MAX_NOMBRE = 100
MAX_PRECIO = 10_000_000
MAX_STOCK = 1_000_000

# 'VAR' está reservado para los artículos "Varios" de Ventas
_PREFIJO_RESERVADO = 'VAR'


def _codigo(texto: str):
    codigo = (texto or '').strip()
    if not codigo:
        return None, "Ingresá el código de barras."
    if re.search(r'\s', codigo):
        return None, "El código no puede tener espacios."
    if not re.fullmatch(r'[A-Za-z0-9\-_.]+', codigo):
        return None, "El código solo puede tener letras, números y guiones."
    if len(codigo) > MAX_CODIGO:
        return None, f"El código es muy largo (máximo {MAX_CODIGO})."
    if codigo.upper().startswith(_PREFIJO_RESERVADO):
        return None, "Los códigos que empiezan con VAR están reservados."
    return codigo, None


def _nombre(texto: str):
    nombre = re.sub(r'\s+', ' ', (texto or '')).strip()
    if not nombre:
        return None, "Ingresá el nombre del producto."
    if len(nombre) > MAX_NOMBRE:
        return None, f"El nombre es muy largo (máximo {MAX_NOMBRE})."
    return nombre, None


def _precio(texto: str):
    if not (texto or '').strip():
        return None, "Ingresá el precio."
    try:
        precio = parse_monto(texto)
    except ValueError:
        return None, ("El precio tiene que ser un número "
                      "(ej: 1500, 1.500 o 1500,50).")
    if precio <= 0:
        return None, "El precio tiene que ser mayor a 0."
    if precio > MAX_PRECIO:
        return None, "El precio es demasiado alto, revisalo."
    return round(precio, 2), None


def _stock(texto: str, permitir_negativo: bool, por_peso: bool = False):
    texto = (texto or '').strip()
    if not texto:
        return 0, None                     # el stock es opcional
    if por_peso:
        try:
            stock = round(float(texto.replace(',', '.')), 3)
        except ValueError:
            return None, "El stock en kilos tiene que ser un número (ej: 12,5)."
        if stock != stock or abs(stock) > MAX_STOCK:
            return None, "El stock es demasiado alto, revisalo."
        if stock < 0 and not permitir_negativo:
            return None, "El stock no puede ser negativo."
        return (int(stock) if stock == int(stock) else stock), None
    if not re.fullmatch(r'-?\d+', texto):
        return None, "El stock tiene que ser un número entero (sin comas)."
    stock = int(texto)
    if stock < 0 and not permitir_negativo:
        return None, "El stock no puede ser negativo."
    if abs(stock) > MAX_STOCK:
        return None, "El stock es demasiado alto, revisalo."
    return stock, None


def validar_producto(barcode: str, name: str, price: str, stock: str,
                     editando: bool = False, unidad: str = 'u'):
    """Devuelve (datos, errores). `datos` tiene barcode, name, price (float)
    y stock (int) limpios; `errores` es un dict campo -> mensaje, vacío si
    todo está bien. Al editar se tolera el stock negativo (lo que dejaron
    las ventas), para poder guardar otros cambios sin tocarlo."""
    errores = {}
    datos = {}
    for campo, (valor, error) in (
            ('barcode', _codigo(barcode)),
            ('name', _nombre(name)),
            ('price', _precio(price)),
            ('stock', _stock(stock, editando, unidad == 'kg'))):
        if error:
            errores[campo] = error
        else:
            datos[campo] = valor
    datos['unidad'] = 'kg' if unidad == 'kg' else 'u'
    return datos, errores
