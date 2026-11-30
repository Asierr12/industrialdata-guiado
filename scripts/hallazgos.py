"""Hallazgos del informe (alumno): tablas y figuras a partir de la publicación vigente.
Uso: docker compose run --rm pipeline python scripts/hallazgos.py
Salida: reports/hallazgos.json y, si matplotlib está instalado, reports/figuras/*.png
(la imagen del pipeline no incluye matplotlib: las tablas se generan igualmente).
"""
import json
from pathlib import Path
import pandas as pd
from industrialdata.common import root, dump
from industrialdata.run import current_snapshot

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
except ImportError:
    plt = None

folder = root(); snap = current_snapshot(folder)
if not snap:
    raise RuntimeError('Ejecute primero el pipeline')
reports = Path(__file__).resolve().parents[1] / 'reports'
figs = reports / 'figuras'; figs.mkdir(parents=True, exist_ok=True)
ep = pd.read_parquet(snap / 'gold/episodes.parquet')
q = pd.read_parquet(snap / 'gold/quality.parquet')
m = pd.read_parquet(snap / 'gold/metrics.parquet')
rep = json.loads((snap / 'report.json').read_text())
rej = json.loads((snap / 'quarantine/rejections.json').read_text())
t0 = pd.Timestamp(m.start_utc.min())
res = {}

# H1: episodios por máquina y regla
res['h1_episodios'] = ep[['machine_id', 'rule', 'start_utc', 'end_utc', 'samples']].to_dict('records')
# H2: reconciliación y motivos de rechazo
res['h2_reconciliacion'] = {k: rep[k] for k in ['input', 'accepted_new', 'duplicates', 'rejected']}
res['h2_motivos'] = pd.Series([r['reason'] for r in rej], dtype=str).value_counts().to_dict()
# H3: intensidad energética horaria
hourly = m[['machine_id', 'start_utc', 'energy_kwh', 'units_ok', 'kwh_per_good_unit', 'energy_coverage']]
median = float(hourly.kwh_per_good_unit.median())
res['h3_mediana'] = median
res['h3_horas_anomalas'] = hourly[hourly.kwh_per_good_unit > median * 1.05].to_dict('records')
res['h3_totales'] = m.groupby('machine_id').agg(kwh=('energy_kwh', 'sum'), units_ok=('units_ok', 'sum'),
                                                units_rejected=('units_rejected', 'sum')).reset_index().to_dict('records')
# H4: cobertura por sensor
res['h4_baja_cobertura'] = q[q.coverage < 1].to_dict('records')

if plt is not None:
    fig, ax = plt.subplots(figsize=(8, 3.2))
    for r in ep.sort_values('start_utc').itertuples():
        a, b = pd.Timestamp(r.start_utc), pd.Timestamp(r.end_utc)
        ax.barh(f'{r.machine_id} · {r.rule}', (b - a).total_seconds() / 60, left=(a - t0).total_seconds() / 60)
    ax.set_xlim(0, 400); ax.set_xlabel('Minutos desde el inicio del periodo (UTC)'); ax.set_title('H1 · Episodios detectados')
    fig.tight_layout(); fig.savefig(figs / 'h1_episodios.png', dpi=90); plt.close(fig)

    pivot = m.pivot(index='start_utc', columns='machine_id', values='kwh_per_good_unit')
    fig, ax = plt.subplots(figsize=(8, 3.2))
    for c in pivot.columns:
        ax.plot(range(len(pivot)), pivot[c], marker='.', label=c)
    ax.set_xlabel('Hora del periodo (UTC)'); ax.set_ylabel('kWh / pieza correcta')
    ax.set_title('H3 · Intensidad energética horaria'); ax.legend(ncol=6, fontsize=7)
    fig.tight_layout(); fig.savefig(figs / 'h3_intensidad.png', dpi=90); plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 3))
    ax.bar(q.sensor_id, q.coverage * 100); ax.set_ylim(99, 100.05)
    ax.set_ylabel('Cobertura (%)'); ax.set_title('H4 · Cobertura por sensor')
    ax.tick_params(axis='x', rotation=90, labelsize=6)
    fig.tight_layout(); fig.savefig(figs / 'h4_cobertura.png', dpi=90); plt.close(fig)
else:
    print('matplotlib no disponible: se omiten las figuras')

dump(reports / 'hallazgos.json', res)
print(json.dumps(res, indent=1, default=str)[:4000])
