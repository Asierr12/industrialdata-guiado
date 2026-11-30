"""Pruebas propias del alumno (A1, A2, A4, A5, A6, A7).
Cada prueba indica qué error concreto detectaría si la implementación fallase.
"""
from datetime import timedelta
import pytest
import pandas as pd
from industrialdata import alumno as a
from industrialdata.common import timestamp
from industrialdata.experimentos import pandas_agregar

pytestmark = pytest.mark.alumno


def base():
    sensor = dict(machine_id='M01', variable='temperature', unit='°C', expected_period_s=60,
                  physical_min=-40, physical_max=200, operational_max=80)
    catalog = dict(start='2026-01-01T00:00:00Z', end='2026-01-01T01:00:00Z')
    row = dict(event_id='e1', sensor_id='M01_temperature', machine_id='M01', variable='temperature', unit='°C',
               timestamp_utc='2026-01-01T00:05:00Z', ingested_at_utc='2026-01-01T00:05:02Z', value=70)
    return row, sensor, catalog


# ---------- A1 ----------
@pytest.mark.parametrize('value', [-40, 200])
def test_A1_limites_fisicos_inclusivos(value):
    """Detecta un error de comparación estricta (< en vez de <=) en el rango físico."""
    row, s, c = base()
    assert a.normalizar(row | {'value': value}, s, c)['value'] == value


@pytest.mark.parametrize('value', [-40.001, 200.5, float('inf')])
def test_A1_fuera_rango_fisico(value):
    """Detecta que se acepten valores imposibles o infinitos."""
    row, s, c = base()
    with pytest.raises(ValueError, match='physical_range'):
        a.normalizar(row | {'value': value}, s, c)


def test_A1_superacion_operativa_se_conserva():
    """Detecta confundir el límite operativo (80) con el físico (200): 90 °C es una incidencia válida."""
    row, s, c = base()
    assert a.normalizar(row | {'value': 90}, s, c)['value'] == 90


def test_A1_fecha_sin_zona():
    """Detecta que se acepten fechas ambiguas sin zona horaria."""
    row, s, c = base()
    with pytest.raises(ValueError, match='timezone_required'):
        a.normalizar(row | {'timestamp_utc': '2026-01-01T00:05:00'}, s, c)


def test_A1_recepcion_tardia_aceptada():
    """Detecta limitar ingested_at_utc a la ventana: un lote puede llegar días después."""
    row, s, c = base()
    out = a.normalizar(row | {'ingested_at_utc': '2026-01-05T10:00:00+02:00'}, s, c)
    assert out['ingested_at_utc'] == '2026-01-05T08:00:00Z'


def test_A1_extremos_ventana_inclusivos_y_fuera():
    """Detecta errores de frontera en la ventana del catálogo."""
    row, s, c = base()
    assert a.normalizar(row | {'timestamp_utc': '2026-01-01T00:00:00Z'}, s, c)
    assert a.normalizar(row | {'timestamp_utc': '2026-01-01T01:00:00Z'}, s, c)
    with pytest.raises(ValueError, match='outside_window'):
        a.normalizar(row | {'timestamp_utc': '2026-01-01T01:01:00Z'}, s, c)


@pytest.mark.parametrize('change,reason', [({'variable': 'power'}, 'invalid_variable'),
                                           ({'value': '70'}, 'numeric_value_required'),
                                           ({'value': None}, 'numeric_value_required'),
                                           ({'timestamp_utc': '2026-01-01T00:05:30Z'}, 'off_grid')])
def test_A1_motivos(change, reason):
    """Detecta motivos de rechazo incorrectos (la cuarentena perdería trazabilidad)."""
    row, s, c = base()
    with pytest.raises(ValueError, match=reason):
        a.normalizar(row | change, s, c)


def test_A1_no_modifica_original():
    """Detecta mutaciones de la fila recibida (rompería la conservación del original)."""
    row, s, c = base()
    original = dict(row)
    a.normalizar(row | {'timestamp_utc': '2026-01-01T01:05:00+01:00'}, s, c)
    assert row == original


# ---------- A2 ----------
def test_A2_duplicado_con_otro_event_id_y_recepcion():
    """Detecta que un reenvío con nuevo event_id se cuente dos veces."""
    row, _, _ = base()
    reenvio = row | {'event_id': 'e2', 'ingested_at_utc': '2026-01-02T00:00:00Z'}
    assert a.clasificar(reenvio, row) == 'duplicate'


def test_A2_int_y_float_mismo_valor():
    """Detecta un falso conflicto por tipo (70 frente a 70.0)."""
    row, _, _ = base()
    assert a.clasificar(row | {'value': 70.0}, row) == 'duplicate'


def test_A2_conflicto_unidad():
    """Detecta que se reemplace silenciosamente una observación contradictoria."""
    row, _, _ = base()
    with pytest.raises(ValueError, match='conflicting_value'):
        a.clasificar(row | {'value': 70.1}, row)


def test_A2_colision_tiene_prioridad():
    """Detecta ignorar la colisión de event_id cuando además hay fila previa."""
    row, _, _ = base()
    with pytest.raises(ValueError, match='event_id_collision'):
        a.clasificar(row, row, True)


# ---------- A4 ----------
def test_A4_tabla_de_verdad_completa():
    """Detecta reglas que afirman paradas con producción desconocida o que mezclan planificado."""
    known = [False, False, True, True, True, True]
    power = [5, 0, 5, 5, 0, 0]
    plan = [True, False, True, False, True, False]
    r = a.estados(known, power, plan, 0.5)
    assert r['idle_consumption'] == [False, False, True, True, False, False]
    assert r['planned_stop'] == [False, False, False, False, True, False]
    assert r['unplanned_stop'] == [False, False, False, False, False, True]


# ---------- A5 ----------
def test_A5_segmento_cruza_limite_horario():
    """Detecta no recortar al periodo: un segmento 00:59–01:00:30 solo aporta 60 s a la hora 00."""
    h0 = timestamp('2026-01-01T00:00:00Z')
    times = [h0 + timedelta(minutes=59), h0 + timedelta(minutes=60, seconds=30)]
    kwh, s = a.energia(times, [12, 12], h0, h0 + timedelta(hours=1), 60)
    assert s == pytest.approx(60) and kwh == pytest.approx(12 * 60 / 3600)
    kwh2, s2 = a.energia(times, [12, 12], h0 + timedelta(hours=1), h0 + timedelta(hours=2), 60)
    assert s2 == pytest.approx(30) and kwh2 == pytest.approx(12 * 30 / 3600)


def test_A5_valor_izquierdo():
    """Detecta usar la potencia derecha o la media en lugar de retener la izquierda."""
    h0 = timestamp('2026-01-01T00:00:00Z')
    times = [h0, h0 + timedelta(minutes=1)]
    assert a.energia(times, [6, 60], h0, h0 + timedelta(hours=1)) == pytest.approx((0.1, 60))


def test_A5_hueco_limite_1_5_cadencias():
    """Detecta un error de frontera: 90 s (=1,5 cadencias) sí cuenta; 91 s no."""
    h0 = timestamp('2026-01-01T00:00:00Z')
    assert a.energia([h0, h0 + timedelta(seconds=90)], [4, 4], h0, h0 + timedelta(hours=1))[1] == pytest.approx(90)
    assert a.energia([h0, h0 + timedelta(seconds=91)], [4, 4], h0, h0 + timedelta(hours=1)) == (0, 0)


# ---------- A6 ----------
def test_A6_cobertura_en_el_umbral():
    """Detecta una comparación estricta incorrecta en la cobertura energética del 95 %."""
    assert a.intensidad(1.0, 4, .95, 1.0, False) == pytest.approx(.25)
    assert a.intensidad(1.0, 4, .9499, 1.0, False) is None


# ---------- A7 ----------
def test_A7_varias_maquinas_y_horas_con_zona():
    """Detecta agrupar por hora local en lugar de UTC y un orden incorrecto."""
    df = pd.DataFrame([
        dict(machine_id='M02', timestamp_utc='2026-01-01T01:30:00+01:00', variable='power', value=1),
        dict(machine_id='M01', timestamp_utc='2026-01-01T01:00:00Z', variable='power', value=5),
        dict(machine_id='M01', timestamp_utc='2026-01-01T00:59:00Z', variable='power', value=3),
    ])
    out = pandas_agregar(df).to_dict('records')
    assert out == [dict(machine_id='M01', hour='2026-01-01 00:00:00', mean_power=3.0, n=1),
                   dict(machine_id='M01', hour='2026-01-01 01:00:00', mean_power=5.0, n=1),
                   dict(machine_id='M02', hour='2026-01-01 00:00:00', mean_power=1.0, n=1)]
