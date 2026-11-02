"""Estadística de ventas de un grupo de productos (ej. "Pan"): cuánto se
vendió por día, por semana y por día de la semana.

Funciones puras (sin base ni pantalla): reciben lo vendido por día y los
días en que el local estuvo abierto, y devuelven todo calculado. Un día
"abierto" es uno con al menos una venta de cualquier producto: así un día
que se cerró no cuenta como "no se vendió pan" ni baja los promedios."""
from datetime import date, timedelta

NOMBRES_DIA = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado',
               'Domingo']


def _fecha(iso: str) -> date:
    return date.fromisoformat(str(iso)[:10])


def _lunes(d: date) -> date:
    return d - timedelta(days=d.weekday())


def variacion(actual: float, anterior: float):
    """Cambio porcentual contra el período anterior (None si no hay base
    para comparar)."""
    if not anterior:
        return None
    return (actual - anterior) / anterior * 100


def calcular(filas: list, dias_abiertos: list, desde: str, hasta: str) -> dict:
    """`filas`: [{'dia': 'YYYY-MM-DD', 'cantidad': x, 'monto': y}] de lo
    vendido del grupo. `dias_abiertos`: fechas 'YYYY-MM-DD' con alguna
    venta. Devuelve:
      dias       -> todos los días del rango: fecha, cantidad, monto,
                    abierto, dia_semana
      totales    -> cantidad, monto, dias_abiertos, promedio (por día
                    abierto), mejor y peor día (entre los abiertos)
      semana_dia -> por día de la semana: promedio, dias, mejor, peor
      semanas    -> por semana (lunes a domingo): cantidad, monto,
                    dias_abiertos, y variación contra la anterior
    """
    d1, d2 = _fecha(desde), _fecha(hasta)
    por_dia = {str(f['dia'])[:10]: f for f in filas}
    abiertos = {str(d)[:10] for d in dias_abiertos}
    # un día con ventas del grupo cuenta como abierto aunque no figure
    abiertos |= set(por_dia)

    dias = []
    d = d1
    while d <= d2:
        iso = d.isoformat()
        f = por_dia.get(iso)
        dias.append({'fecha': iso, 'dia_semana': d.weekday(),
                     'cantidad': float(f['cantidad']) if f else 0.0,
                     'monto': float(f['monto']) if f else 0.0,
                     'abierto': iso in abiertos})
        d += timedelta(days=1)

    activos = [x for x in dias if x['abierto']]
    total = sum(x['cantidad'] for x in dias)
    monto = sum(x['monto'] for x in dias)
    totales = {
        'cantidad': total, 'monto': monto, 'dias_abiertos': len(activos),
        'promedio': total / len(activos) if activos else 0.0,
        'mejor': max(activos, key=lambda x: x['cantidad']) if activos else None,
        'peor': min(activos, key=lambda x: x['cantidad']) if activos else None,
    }

    semana_dia = []
    for w in range(7):
        del_dia = [x for x in activos if x['dia_semana'] == w]
        semana_dia.append({
            'dia': NOMBRES_DIA[w], 'dias': len(del_dia),
            'promedio': (sum(x['cantidad'] for x in del_dia) / len(del_dia)
                         if del_dia else 0.0),
            'mejor': max((x['cantidad'] for x in del_dia), default=0.0),
            'peor': min((x['cantidad'] for x in del_dia), default=0.0)})
    con_datos = [s for s in semana_dia if s['dias'] >= 1]
    for s in semana_dia:
        s['marca'] = None
    if len(con_datos) >= 2:
        max(con_datos, key=lambda s: s['promedio'])['marca'] = 'mejor'
        min(con_datos, key=lambda s: s['promedio'])['marca'] = 'peor'

    semanas = {}
    for x in dias:
        lunes = _lunes(_fecha(x['fecha']))
        s = semanas.setdefault(lunes, {
            'desde': lunes.isoformat(),
            'hasta': (lunes + timedelta(days=6)).isoformat(),
            'cantidad': 0.0, 'monto': 0.0, 'dias_abiertos': 0,
            'completa': lunes >= d1 and lunes + timedelta(days=6) <= d2})
        s['cantidad'] += x['cantidad']
        s['monto'] += x['monto']
        s['dias_abiertos'] += 1 if x['abierto'] else 0
    lista = [semanas[k] for k in sorted(semanas)]
    for i, s in enumerate(lista):
        previa = lista[i - 1] if i else None
        # solo se compara una semana completa con otra completa
        s['variacion'] = (variacion(s['cantidad'], previa['cantidad'])
                          if previa and s['completa'] and previa['completa']
                          else None)
    return {'dias': dias, 'totales': totales, 'semana_dia': semana_dia,
            'semanas': lista}
