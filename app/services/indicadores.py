"""Indicadores para decidir, calculados a partir del análisis de un período
(ver Database.get_analisis_periodo). Son funciones puras: no tocan la base ni
la pantalla."""

NOMBRES_DIA = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado',
               'Domingo']


def variacion(actual: float, anterior: float):
    """Cambio porcentual contra el período anterior (None si no hay con qué
    comparar)."""
    if not anterior:
        return None
    return (actual - anterior) / abs(anterior) * 100


def _por_dia(totales: dict, clave: str) -> float:
    dias = totales.get('dias') or 0
    return totales[clave] / dias if dias else 0.0


def _margen(t: dict):
    return t['resultado'] / t['vendido'] * 100 if t['vendido'] else None


def _gastos_pct(t: dict):
    return t['gastos'] / t['vendido'] * 100 if t['vendido'] else None


def calcular_indicadores(analisis: dict) -> dict:
    """Devuelve cada indicador como (valor, variación vs. el período
    anterior). Valor None = no hay datos para calcularlo."""
    t = analisis['actual']['totales']
    a = analisis['anterior']
    ventas_dia, ventas_dia_a = _por_dia(t, 'total_ventas'), _por_dia(a, 'total_ventas')
    cant_dia, cant_dia_a = _por_dia(t, 'ventas'), _por_dia(a, 'ventas')
    margen, margen_a = _margen(t), _margen(a)
    gastos_pct, gastos_pct_a = _gastos_pct(t), _gastos_pct(a)

    # Si el período con el que se compara empieza antes de que hubiera
    # datos, la comparación engañaría: no se muestran variaciones.
    if not analisis.get('anterior_completo', True):
        ventas_dia_a = cant_dia_a = margen_a = gastos_pct_a = None
        a = dict(a, ticket_promedio=0)

    def dif_puntos(x, y):
        return None if x is None or y is None else x - y

    mix_base = t['efectivo'] + t['transferencia'] + t['posnet'] + t['fiado']
    mix = {k: (t[k] / mix_base * 100 if mix_base else 0.0)
           for k in ('efectivo', 'transferencia', 'posnet', 'fiado')}
    return {
        'ventas_por_dia': (ventas_dia, variacion(ventas_dia, ventas_dia_a or 0)),
        'cant_por_dia': (cant_dia, variacion(cant_dia, cant_dia_a or 0)),
        'ticket': (t['ticket_promedio'],
                   variacion(t['ticket_promedio'], a['ticket_promedio'])),
        # Cuánto queda de cada $100 vendidos (la variación va en puntos)
        'margen': (margen, dif_puntos(margen, margen_a)),
        'gastos_pct': (gastos_pct, dif_puntos(gastos_pct, gastos_pct_a)),
        'retiros_vs_resultado': (
            t['retiros'] / t['resultado'] * 100 if t['resultado'] > 0 else None,
            None),
        'fiado_pendiente': (t['fiado_pendiente'], None),
        'fiado_pct': (t['fiado'] / t['total_ventas'] * 100
                      if t['total_ventas'] else None, None),
        'mix': (mix, None),
    }


def dias_de_la_semana(analisis: dict) -> list:
    """Cómo se vende cada día de la semana, de lunes a domingo. Se compara
    lo vendido **por hora abierta** (horas entre la primera y la última
    venta del día), así un día que abre menos horas, como el domingo, no
    parece flojo. Cada fila: día, promedio vendido por día, horas abierto
    en promedio, vendido por hora, diferencia contra el promedio por hora y
    marca ('mejor'/'peor'/None)."""
    semana = analisis['semana']
    filas = []
    for i in range(7):
        s = semana[i]
        dcv = s['dias_con_ventas']
        horas = s['horas'] / dcv if dcv else 0.0
        filas.append({
            'dia': NOMBRES_DIA[i], 'dias': s['dias'],
            'promedio': s['total'] / s['dias'] if s['dias'] else 0.0,
            'ventas_por_dia': s['ventas'] / s['dias'] if s['dias'] else 0.0,
            'horas': horas,
            'por_hora': s['total'] / s['horas'] if s['horas'] else 0.0,
            'vs_promedio': None, 'marca': None})
    total = sum(semana[i]['total'] for i in range(7))
    horas_total = sum(semana[i]['horas'] for i in range(7))
    general = total / horas_total if horas_total else 0.0
    for f in filas:
        if f['horas'] and general:
            f['vs_promedio'] = (f['por_hora'] - general) / general * 100
    # Con al menos 2 de ese día tiene sentido marcar mejor y peor
    candidatas = [f for f in filas if f['dias'] >= 2 and f['horas']]
    if len(candidatas) >= 2:
        max(candidatas, key=lambda f: f['por_hora'])['marca'] = 'mejor'
        min(candidatas, key=lambda f: f['por_hora'])['marca'] = 'peor'
    return filas


def _fila_hora(h: dict, total: float) -> dict:
    return {'franja': f"{h['hora']:02d}:00 a {(h['hora'] + 1) % 24:02d}:00",
            'ventas': int(h['ventas']), 'total': float(h['total']),
            'promedio': float(h['promedio']),
            'ventas_por_dia': float(h['ventas_por_dia']),
            'dias_abierto': int(h['dias_abierto']),
            'pct': float(h['total']) / total * 100 if total else 0.0}


def horas_fuertes(analisis: dict, cantidad: int = 5) -> list:
    """Las horas en que más se vende (las `cantidad` primeras), por lo que
    se vende en promedio cada día que el local está abierto a esa hora."""
    horas = analisis['horas']
    total = sum(float(h['total']) for h in horas)
    return [_fila_hora(h, total) for h in horas[:cantidad]]


def horas_flojas(analisis: dict, cantidad: int = 5) -> list:
    """Las horas en que menos se vende, mirando solo las horas en que el
    local estuvo abierto (de la primera a la última venta de cada día), de
    la más floja hacia arriba. Con varios días de datos, se ignoran las
    horas vistas en un solo día para no sacar conclusiones de un caso."""
    horas = analisis['horas']
    total = sum(float(h['total']) for h in horas)
    minimo = 2 if analisis.get('dias', 0) >= 7 else 1
    candidatas = [h for h in horas if h['dias_abierto'] >= minimo]
    candidatas.sort(key=lambda h: h['promedio'])
    return [_fila_hora(h, total) for h in candidatas[:cantidad]]


def top_productos(resumen: dict) -> dict:
    """Los productos más vendidos con su peso en lo vendido, y cuánto se
    vendió como "Varios" (sin producto cargado, no se puede ranquear)."""
    total = resumen.get('detalle_total') or 0.0
    filas = [{'puesto': i, 'producto': p['producto'],
              'unidades': int(p['cantidad']), 'monto': float(p['monto']),
              'pct': float(p['monto']) / total * 100 if total else 0.0}
             for i, p in enumerate(resumen['productos'], start=1)]
    varios = resumen.get('varios') or 0.0
    return {'filas': filas, 'varios': varios,
            'varios_pct': varios / total * 100 if total else 0.0}
