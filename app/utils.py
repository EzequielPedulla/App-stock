"""Utilidades de formato compartidas entre vistas, controladores y
servicios de exportación."""

from datetime import datetime

_FORMATOS_FECHA_HORA = (
    '%Y-%m-%d %H:%M:%S.%f',
    '%Y-%m-%d %H:%M:%S',
    '%Y-%m-%dT%H:%M:%S.%f',
    '%Y-%m-%dT%H:%M:%S',
)


def formatear_fecha_hora(fecha) -> str:
    """Convierte una fecha guardada en la base (ISO, con hora) al formato
    argentino 'DD/MM/AAAA HH:MM'. Si viene sin hora, o no matchea ningún
    formato conocido, devuelve el día en 'DD/MM/AAAA' o el texto original."""
    texto = str(fecha)
    for formato in _FORMATOS_FECHA_HORA:
        try:
            dt = datetime.strptime(texto, formato)
            return dt.strftime('%d/%m/%Y %H:%M')
        except ValueError:
            continue
    try:
        dt = datetime.strptime(texto[:10], '%Y-%m-%d')
        return dt.strftime('%d/%m/%Y')
    except ValueError:
        return texto


def parse_monto(texto):
    """Lee un monto tipeado en cualquier formato habitual: 14520, 14520,50,
    14.520 (punto de miles), 14.520,50, $ 1.500.000 o 1500.5. Devuelve
    None si está vacío y lanza ValueError si no es un número válido.

    El punto con exactamente tres dígitos después ("14.520") se toma como
    separador de miles, porque así se escriben los pesos acá; con uno o dos
    dígitos ("1500.5", "1500.50") es decimal."""
    t = str(texto or '').strip().replace('$', '').replace(' ', '')
    if not t:
        return None
    if ',' in t:                                  # 1.500,50
        t = t.replace('.', '').replace(',', '.')
    elif t.count('.') > 1:                        # 1.500.000
        t = t.replace('.', '')
    elif '.' in t:
        entero, dec = t.split('.')
        if len(dec) == 3 and entero.isdigit() and int(entero) > 0:
            t = entero + dec                      # 14.520
    valor = float(t)
    if valor != valor or valor in (float('inf'), float('-inf')):
        raise ValueError("monto inválido")
    return valor


def numero_monto(texto) -> float:
    """Como parse_monto, pero un campo vacío también es ValueError (para
    campos obligatorios)."""
    valor = parse_monto(texto)
    if valor is None:
        raise ValueError("monto vacío")
    return valor


def texto_monto(valor) -> str:
    """Un monto para dejar escrito en un campo editable, sin miles y sin
    ceros de más: 14520 -> '14520', 1500.5 -> '1500,50'."""
    valor = round(float(valor), 2)
    if valor == int(valor):
        return str(int(valor))
    return f"{valor:.2f}".replace('.', ',')


def monto(valor) -> str:
    """Pesos con punto de miles y coma decimal, sin centavos si es redondo:
    13500 -> '$13.500', 1500.5 -> '$1.500,50'."""
    valor = round(float(valor), 2)
    negativo = valor < 0
    entero, _, dec = f"{abs(valor):.2f}".partition('.')
    texto = f"{int(entero):,}".replace(",", ".")
    if dec != "00":
        texto += "," + dec
    return ("-$" if negativo else "$") + texto


_DIAS_SEMANA = ('Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom')


def texto_dia(fecha_iso: str) -> str:
    """'2026-10-14' -> 'Mié 14/10' (día de la semana en español)."""
    d = datetime.strptime(fecha_iso[:10], '%Y-%m-%d')
    return f"{_DIAS_SEMANA[d.weekday()]} {d.strftime('%d/%m')}"
