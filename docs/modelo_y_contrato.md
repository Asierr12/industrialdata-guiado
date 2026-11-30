# Modelo y contrato de datos · H1–H2

Autor: Asier Núñez Correa · Datos sintéticos del simulador (semilla 42, 6 máquinas, 1440 min). Ningún valor procede de una planta real.

## Preguntas del responsable de planta

| Pregunta | Utilidad | Datos necesarios |
|---|---|---|
| ¿Qué máquina superó sus límites operativos de temperatura o vibración, cuándo y durante cuánto? | Priorizar inspecciones | Telemetría temperature/vibration + `operational_max` del catálogo |
| ¿Cuándo se consumió energía sin producir? | Detectar coste evitable | Potencia, producción por intervalos, umbral `idle_kw` |
| ¿Qué paradas estaban planificadas y cuáles no? | Separar mantenimiento previsto de incidencias | Potencia, producción, mantenimiento con `planned` |
| ¿Cuánta energía (kWh) y cuántos kWh por pieza correcta consume cada máquina por hora? | Eficiencia energética | Potencia con cadencia, producción completa en la hora |
| ¿Son fiables los datos? (cobertura, duplicados, conflictos, rechazos) | Saber qué conclusiones pueden sostenerse | Rejilla esperada, cuarentena, informe de carga |

## Modelo

```mermaid
erDiagram
  MACHINES ||--|{ SENSORS : "tiene (1:N)"
  SENSORS ||--o{ TELEMETRY : "emite (1:N)"
  MACHINES ||--o{ PRODUCTION : "registra intervalos (1:N)"
  MACHINES ||--o{ MAINTENANCE : "recibe (1:N)"
  RUNS ||--o{ TELEMETRY : "first_run_id"
  MACHINES { text machine_id PK "M01..M06" text machine_type text location }
  SENSORS { text sensor_id PK "machine_variable" text machine_id FK text variable text unit int expected_period_s float operational_min float operational_max float physical_min float physical_max }
  TELEMETRY { text event_id UK text sensor_id FK timestamp timestamp_utc PK2 float value text unit timestamp ingested_at_utc text source_file int source_line text source_sha256 text first_run_id }
  PRODUCTION { text production_id PK text machine_id FK timestamp start_utc timestamp end_utc text product_id int units_ok int units_rejected }
  MAINTENANCE { text maintenance_id PK text machine_id FK timestamp start_utc timestamp end_utc bool planned text intervention_type }
```

- **Fuentes**: telemetría en JSON Lines (eventos semiestructurados, una línea por evento, tolera líneas rotas sin perder el resto), producción y mantenimiento en CSV (tablas empresariales con esquema fijo: un CSV inválido aborta el lote completo), catálogo en PostgreSQL (datos maestros con integridad referencial). Se guarda el original en `raw/` con su SHA256 para poder reprocesar y auditar.
- **Clave de observación**: `(sensor_id, timestamp_utc)`. `event_id` identifica el envío, no la observación: un reenvío con otro `event_id` y mismo contenido es duplicado.
- **Máquina–sensor**: `sensor → máquina` es una **función** (cada sensor pertenece a exactamente una máquina). `máquina → sensor` **no** es función: una máquina tiene 3 (motores) o 4 sensores (bombas y compresores, con presión). Por eso `machine_id` de la fila debe coincidir con la del sensor (A1).
- **Cardinalidades** (perfil de 24 h): 6 máquinas, 22 sensores, 22 × 1441 = 31.702 posiciones de rejilla (incluido el extremo final), 8.640 intervalos de producción (1 por máquina y minuto), 2 intervenciones de mantenimiento.
- **Conjuntos de máquinas**: catálogo = producción = telemetría válida = {M01…M06}; mantenimiento = {M05, M06} ⊂ catálogo; catálogo − mantenimiento = {M01…M04} (máquinas sin intervenciones, no huérfanas). La única clave huérfana es `M999` en una fila de telemetría, que se rechaza como `invalid_machine_id`.
- **Tiempo**: todo en UTC ISO‑8601 con `Z`. Intervalos semiabiertos `[start, end)`. Cadencia 60 s. El extremo `end` del catálogo se acepta solo como vecino para integrar energía.

## Diccionario

| Fuente / tabla | Campo | Tipo | Unidad / zona | Obligatorio | Restricciones | Procedencia |
|---|---|---|---|---|---|---|
| telemetry (JSONL) | event_id | texto | — | sí | no vacío; no puede apuntar a dos claves distintas | simulador |
| telemetry | sensor_id | texto | — | sí | existe en catálogo | simulador |
| telemetry | machine_id, variable, unit | texto | — | sí | iguales a los del sensor | simulador |
| telemetry | timestamp_utc | fecha | UTC, con zona | sí | dentro de `[start, end]`, en rejilla de 60 s | simulador |
| telemetry | value | real | °C, mm/s, kW, bar | sí | finito, no booleano, en rango físico | simulador |
| telemetry | ingested_at_utc | fecha | UTC | no | puede ser posterior al periodo (tardío) | simulador |
| silver.telemetry | source_file, source_line, source_sha256, first_run_id | texto/entero | — | sí | procedencia de la primera aceptación | pipeline |
| production.csv | units_ok, units_rejected | entero | piezas | sí | ≥ 0; intervalos sin solape por máquina | ERP simulado |
| maintenance.csv | planned | booleano | — | sí | `true`/`false` | GMAO simulado |
| sensors (SQL) | operational_max | real | unidad del sensor | sí | límite de incidencia, no de rechazo | catálogo |
| sensors (SQL) | physical_min/max | real | unidad del sensor | sí | límite de rechazo | catálogo |

## Contratos

- **Esquema**: versión 1.0 en `manifest.json`; el CSV debe tener exactamente las columnas esperadas.
- **Duplicados y conflictos** (A2): prevalece la primera observación aceptada; mismo contenido → `duplicate`; distinto valor → `conflicting_value` a cuarentena; `event_id` reutilizado para otra clave → `event_id_collision`.
- **Desconocido ≠ cero**: sin producción que cubra toda la muestra no se afirma parada ni consumo improductivo; sin cobertura energética ≥ 95 % no se calcula intensidad.
- **Totales**: `input = accepted_new + duplicates + rejected` en cada carga.
- **Publicación**: instantánea completa en `snapshots/<run_id>/` y cambio atómico de `current.json`; si falla, el panel sigue leyendo la anterior.
- **Lotes tardíos**: se añaden sin alterar lo ya aceptado; la cobertura mejora y los episodios se recalculan.

## Indicadores

| Indicador | Unidad | Granularidad | Fórmula | Datos necesarios | No evaluable cuando | Prueba |
|---|---|---|---|---|---|---|
| Cobertura | % | sensor | presentes / esperadas en rejilla `[start,end)` | telemetría, cadencia | — | `test_quality_counts` |
| Energía | kWh | máquina·hora | Σ P(izq) · Δt / 3600, Δt ≤ 1,5 cadencias, recortado a la hora | potencia | huecos: se reporta cobertura | `test_A5_*`, P07 |
| Intensidad | kWh/pieza correcta | máquina·hora | kWh / units_ok | energía + producción completa | cobertura < 95 %, producción incompleta, intervalo cruzado o units_ok = 0 | `test_A6_*`, P08 |
| Tasa de rechazo | % | máquina·hora | rejected / (ok + rejected) | producción | ok + rejected = 0 | panel |
| Episodios | nº, s | máquina·regla | ≥ 5 (temp.), ≥ 3 (vib.), ≥ 10 (resto) muestras consecutivas sin hueco > 1,5 cadencias | telemetría, producción, mantenimiento | — | `test_expected_episodes` |
