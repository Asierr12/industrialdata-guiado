"""TU TRABAJO. Los contratos completos y ejemplos están en docs/GUIA.md.
No importes soluciones externas ni leas escenarios_esperados.json desde el detector.
Las funciones deben trabajar con los argumentos recibidos, sin valores fijos de la demo.
"""
import math
from numbers import Real
from .common import timestamp, iso

# Campos de negocio que identifican el contenido de una observación (A2).
BUSINESS_FIELDS = ('machine_id', 'variable', 'unit', 'value')


def normalizar(row, sensor, catalog):
    """A1. Devuelve una COPIA validada y con fechas UTC, o lanza ValueError.
    Comprueba máquina/variable/unidad contra sensor; fechas con zona; ventana
    inclusiva del catálogo; valor numérico finito (no bool), rango FÍSICO y rejilla.
    Una superación del rango operativo se conserva. No modifiques row.
    """
    out = dict(row)  # copia superficial: nunca modificamos la fila recibida

    # 1. Coherencia con el sensor declarado en el catálogo.
    for field in ('machine_id', 'variable', 'unit'):
        if out.get(field) != sensor[field]:
            raise ValueError('invalid_' + field)

    # 2. Fechas: timestamp() lanza ValueError si es ilegible o no tiene zona.
    observed = timestamp(out['timestamp_utc'])
    out['timestamp_utc'] = iso(observed)
    if out.get('ingested_at_utc') is not None:
        # La recepción puede ser posterior al periodo (lote tardío): solo se normaliza.
        out['ingested_at_utc'] = iso(timestamp(out['ingested_at_utc']))

    # 3. Ventana del catálogo, límites inclusivos (el final sirve de vecino para energía).
    start = timestamp(catalog['start'])
    end = timestamp(catalog['end'])
    if not start <= observed <= end:
        raise ValueError('outside_window')

    # 4. Valor numérico real; bool es subclase de int y se rechaza explícitamente.
    value = out.get('value')
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError('numeric_value_required')
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('physical_range')

    # 5. Rango FÍSICO (inclusivo). El rango operativo NO se aplica aquí: es una incidencia.
    if not sensor['physical_min'] <= value <= sensor['physical_max']:
        raise ValueError('physical_range')

    # 6. Rejilla temporal: segundos desde el inicio múltiplos de la cadencia.
    offset = (observed - start).total_seconds()
    period = sensor['expected_period_s']
    if offset % period != 0:
        raise ValueError('off_grid')

    out['value'] = value  # float homogéneo para Parquet
    return out


def clasificar(row, previous, event_collision=False):
    """A2. Devuelve 'new' o 'duplicate'; conflicto -> ValueError.
    event_collision -> event_id_collision. Si previous existe, comparar
    machine_id, variable, unit y value; diferencia -> conflicting_value.
    Mismo contenido de negocio = duplicado aunque cambien event_id o recepción.
    """
    if event_collision:
        raise ValueError('event_id_collision')
    if previous is None:
        return 'new'
    for field in BUSINESS_FIELDS:
        a, b = row.get(field), previous.get(field)
        if field == 'value':
            # Comparación numérica: 90 y 90.0 son el mismo valor de negocio.
            if float(a) != float(b):
                raise ValueError('conflicting_value')
        elif a != b:
            raise ValueError('conflicting_value')
    return 'duplicate'


def superaciones(values, limit):
    """A3. Lista de bool: valor estrictamente mayor que limit.
    La agrupación temporal, 5/3 muestras y corte de huecos ya están proporcionados.
    """
    return [float(v) > limit for v in values]


def estados(known_zero, values, planned, idle_kw):
    """A4. Dict con listas bool: idle_consumption, planned_stop, unplanned_stop.
    known_zero implica producción conocida y cero unidades (correctas+rechazadas).
    Consumo improductivo: cero producción y potencia > umbral.
    Parada: cero producción y potencia <= umbral; dividir según planned.
    No afirmar parada/consumo improductivo cuando producción es desconocida.
    """
    if not len(known_zero) == len(values) == len(planned):
        raise ValueError('length_mismatch')
    idle, planned_stop, unplanned_stop = [], [], []
    for zero, power, plan in zip(known_zero, values, planned):
        zero = bool(zero)
        high = float(power) > idle_kw
        stop = zero and not high
        idle.append(zero and high)
        planned_stop.append(stop and bool(plan))
        unplanned_stop.append(stop and not bool(plan))
    return {'idle_consumption': idle, 'planned_stop': planned_stop, 'unplanned_stop': unplanned_stop}


def energia(times, values, start, end, cadence=60):
    """A5. Devuelve (kWh, segundos cubiertos) para [start,end).
    Fechas ordenadas con zona. Retención del valor izquierdo entre muestras.
    Solo huecos positivos <= 1.5*cadence; recortar al periodo; no extrapolar.
    """
    if len(times) != len(values):
        raise ValueError('length_mismatch')
    pairs = sorted(zip(times, values), key=lambda p: p[0])
    kwh = 0.0
    seconds = 0.0
    for (t0, p0), (t1, _) in zip(pairs, pairs[1:]):
        gap = (t1 - t0).total_seconds()
        if gap <= 0 or gap > 1.5 * cadence:
            continue  # duplicado temporal o hueco: no se inventa energía
        a = max(t0, start)
        b = min(t1, end)
        covered = (b - a).total_seconds()
        if covered <= 0:
            continue  # segmento fuera de [start, end)
        kwh += float(p0) * covered / 3600.0  # kW * h = kWh
        seconds += covered
    return kwh, seconds


def intensidad(kwh, units_ok, energy_coverage, production_coverage, crossing):
    """A6. kWh/pieza correcta o None si no es evaluable.
    Requiere cobertura energética >= .95, producción >= .999999,
    ausencia de intervalos cruzados y units_ok > 0. No inventar ceros.
    """
    if kwh is None or units_ok is None or energy_coverage is None or production_coverage is None:
        return None
    if energy_coverage < .95 or production_coverage < .999999 or crossing or units_ok <= 0:
        return None
    return kwh / units_ok
