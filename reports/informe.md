# Informe técnico · IndustrialData

**Alumno:** Asier Núñez Correa · **Módulo:** Sistemas de Big Data (UT1 · RA1) · IES Ataulfo Argenta
**Fecha:** 30/11/2026 · **Repositorio:** `https://github.com/Asierr12/industrialdata-guiado` · **Versión:** etiqueta `v1.0`

> Todos los datos de este informe son **sintéticos**, generados por el simulador del proyecto (semilla 42, 6 máquinas, 24 h desde 2026‑01‑12T00:00Z). No son observaciones de una planta real. Las incidencias son **alertas por umbral**, no fallos mecánicos confirmados.

## 1. Problema y alcance

Una planta industrial ficticia del entorno de Castro Urdiales y Bizkaia dispone de seis máquinas (dos motores, dos bombas y dos compresores) con sensores de temperatura, vibración, potencia y, en bombas y compresores, presión. El responsable de planta necesita responder cinco preguntas:

1. ¿Qué máquina superó sus límites operativos de temperatura o vibración, cuándo y durante cuánto tiempo?
2. ¿Cuándo se consumió energía sin producir?
3. ¿Qué paradas estaban planificadas y cuáles no?
4. ¿Cuánta energía (kWh) y cuántos kWh por pieza correcta consume cada máquina cada hora?
5. ¿Hasta qué punto son fiables los datos que sostienen esas respuestas?

**Objetivo:** construir una plataforma reproducible que ingiera cuatro fuentes heterogéneas, valide y reconcilie los datos, detecte incidencias, calcule indicadores con su tratamiento de datos incompletos y los publique en un panel.

**Límites:** periodo de 24 h, cadencia de 60 s, operación planificada durante todo el intervalo (el simulador no genera turnos), Spark en modo local y procesamiento en memoria.

## 2. Arquitectura y modelo

### 2.1 Arquitectura

```
 Simulador ──► raw/ (JSONL, CSV, originales + SHA256)
                 │
 PostgreSQL ─────┤ catálogo (máquinas, sensores, límites, ventanas)
 (catálogo)      ▼
           Lectura y procedencia  ──►  A1 validar/normalizar  ──► cuarentena (motivo, fichero, línea, hash)
                                         A2 duplicados/conflictos
                                             │
                                             ▼
                               Silver: telemetry/production/maintenance (Parquet)
                                             │
                     A3 umbrales · A4 estados · A5 energía · A6 intensidad
                                             │
                                             ▼
                 Gold: episodes (Parquet + Avro), metrics, quality ──► snapshots/<run_id>/
                                             │            current.json (cambio atómico)
                                             ▼
                                   Panel Streamlit (3 vistas)
```

| Componente | Origen | Función |
|---|---|---|
| `compose.yaml`, Dockerfiles, PostgreSQL con volumen `pgdata` | Proporcionado | Servicios `db`, `pipeline`, `simulator`, `dashboard` y `spark` (perfil) con healthcheck y configuración en `.env` |
| `generate.py` | Proporcionado | Datos sintéticos reproducibles y escenarios S01–S08 |
| `ingest.py`, `analyze.py`, `run.py` | Proporcionado | Lectura, procedencia, integración temporal, agrupación de episodios, publicación atómica |
| **`alumno.py` (A1–A6)** | **Propio** | Validación, duplicados, reglas, energía e intensidad |
| **`experimentos.py` (A7)** | **Propio** | Agregación equivalente pandas/Spark |
| **`tests/test_propias.py`, `scripts/hallazgos.py`** | **Propio** | 24 pruebas propias; tablas y figuras de hallazgos |

### 2.2 Modelo de datos

- **Claves:** `machine_id` (máquina), `sensor_id` (sensor), `(sensor_id, timestamp_utc)` (observación), `event_id` (envío), `production_id`, `maintenance_id`.
- **Cardinalidades:** máquina 1:N sensor (3 o 4), sensor 1:N observación, máquina 1:N intervalo de producción y 1:N intervención. La relación sensor → máquina es una función; máquina → sensor no lo es.
- **Volumen del perfil de 24 h:** 22 sensores × 1441 posiciones = 31.702 posiciones de rejilla; 31.697 líneas de telemetría leídas; 8.640 intervalos de producción; 2 intervenciones.
- **Contrato temporal:** UTC con zona obligatoria, intervalos semiabiertos `[start, end)`, cadencia 60 s. El instante `end` del catálogo se acepta solo como vecino para integrar energía.

El modelo completo, el diccionario de datos y la tabla de indicadores están en `docs/modelo_y_contrato.md`.

## 3. Proceso y decisiones de calidad

| Actividad | Regla implementada | Decisión clave | Pruebas |
|---|---|---|---|
| A1 | Coherencia con el sensor; fecha con zona; ventana inclusiva; valor numérico finito no booleano; rango físico inclusivo; rejilla de 60 s | El rango **operativo** no rechaza: 90 °C es una incidencia válida | 6 públicas + 14 propias |
| A2 | Colisión de `event_id` → error; sin previa → `new`; igual contenido → `duplicate`; distinto → `conflicting_value` | Prevalece la primera observación aceptada; comparación numérica | 1 pública + 4 propias |
| A3 | `valor > límite` | Igualdad al límite no supera | 1 pública |
| A4 | Con producción conocida igual a cero: potencia > `idle_kw` → consumo improductivo; ≤ → parada planificada o no | Producción desconocida ≠ parada | 1 pública + 1 propia |
| A5 | Retención izquierda; 0 < Δt ≤ 1,5 cadencias; recorte a `[start, end)`; sin extrapolar | Un hueco reduce la cobertura, no inventa energía | 1 pública + 3 propias |
| A6 | kWh/pieza solo con cobertura ≥ 0,95, producción completa, sin intervalos cruzados y piezas > 0 | `None`, nunca 0, si no es evaluable | 5 públicas + 1 propia |

**Trazabilidad.** Cada fila Silver conserva `source_file`, `source_line`, `source_sha256` y `first_run_id`. Cada rechazo conserva fichero, línea, hash, motivo y la línea original. Ejemplo: el episodio `temperature_high` de M01 (01:00–01:05Z) se justifica con las líneas de `telemetry_001.jsonl` cuyos valores son 90 °C, frente a un `operational_max` de 80.

**Reconciliación.** En cada carga se cumple `input = accepted_new + duplicates + rejected`:

| Carga | input | accepted_new | duplicates | rejected | filas canónicas |
|---|---:|---:|---:|---:|---:|
| 1ª (inicial) | 31.697 | 31.691 | 1 | 5 | 31.691 |
| 2ª (repetición) | 31.697 | 0 | 31.692 | 5 | 31.691 |
| 3ª (lote tardío) | 31.698 | 1 | 31.692 | 5 | 31.692 |

La carga inicial en Docker, con el catálogo leído de PostgreSQL (`run_id` c949d53b…, 2,0 s), da exactamente estas cifras; la evidencia está en `reports/evidencias/carga_docker.json`. La repetición no añade ninguna fila (idempotencia, P02). El lote tardío añade exactamente la observación de M01·temperatura de las 00:30Z, recibida una hora después del cierre del periodo (P06).

**Publicación.** Cada ejecución escribe una instantánea completa y solo después sustituye `current.json` de forma atómica. Si una carga falla, el panel sigue mostrando la última publicación válida (P11, `test_failed_run_keeps_pointer`).

## 4. Hallazgos

### H1 · Seis episodios, uno por escenario, con evidencia trazable

![Episodios](figuras/h1_episodios.png)

| Máquina | Regla | Inicio (UTC) | Fin exclusivo (UTC) | Muestras |
|---|---|---|---|---:|
| M01 | temperature_high | 01:00 | 01:05 | 5 |
| M02 | vibration_high | 02:00 | 02:03 | 3 |
| M03 | missing_temperature | 03:00 | 03:10 | 10 |
| M04 | idle_consumption | 04:00 | 04:10 | 10 |
| M05 | planned_stop | 05:00 | 05:10 | 10 |
| M06 | unplanned_stop | 06:00 | 06:10 | 10 |

- **Interpretación:** las reglas distinguen superaciones de umbral, ausencia de datos, consumo sin producción y paradas. La parada de M05 coincide con la inspección programada MT01. La de M06 no tiene mantenimiento planificado, y la intervención MT02 empieza justo al terminar.
- **Limitación:** son alertas por umbral sobre datos simulados. La coincidencia con mantenimiento no demuestra la causa, y el final del episodio marca el intervalo detectado, no una recuperación física certificada.

### H2 · La calidad de los datos cambia la conclusión sobre el consumo

Si la segunda carga se hubiera añadido sin la clave `(sensor_id, timestamp_utc)`, Silver tendría 63.382 filas en lugar de 31.691. Toda la energía integrada por suma de muestras se duplicaría: M01 pasaría de 48,0 a 96,0 kWh/día y la intensidad de 0,0167 a 0,0333 kWh/pieza. Es decir, se concluiría que la planta consume el doble.

Del mismo modo, antes de recibir el lote tardío la cobertura de M01·temperatura era 1439/1440 (99,93 %). Tras incorporarlo es del 100 %. Conclusiones sobre ese minuto tomadas antes de la llegada tardía habrían sido incompletas.

| Motivo de rechazo (cuarentena) | Filas |
|---|---:|
| `conflicting_value` (misma clave, 70 en lugar del valor aceptado) | 1 |
| Fecha ilegible | 1 |
| `invalid_unit` | 1 |
| `invalid_machine_id` (M999, clave huérfana) | 1 |
| JSON mal formado | 1 |

- **Interpretación:** sin control de duplicados, conflictos y llegadas tardías, los totales dependen del número de veces que se procesa un fichero, no de la realidad de la planta.
- **Limitación:** el escenario solo contiene un duplicado y un conflicto. En una planta real la proporción podría ser muy distinta.

### H3 · El consumo improductivo de M04 encarece un 20 % la pieza en esa hora

![Intensidad](figuras/h3_intensidad.png)

| Máquina | kWh/día | Piezas correctas | Piezas rechazadas | Horas evaluables |
|---|---:|---:|---:|---:|
| M01 | 48,00 | 2.880 | 15 | 24/24 |
| M02 | 47,99 | 2.880 | 15 | 24/24 |
| M03 | 48,02 | 2.880 | 15 | 24/24 |
| M04 | 48,01 | 2.860 | 15 | 24/24 |
| M05 | 47,64 | 2.860 | 14 | 24/24 |
| M06 | 47,66 | 2.860 | 15 | 24/24 |

La mediana horaria es de 0,01667 kWh/pieza correcta. En la hora 04:00Z, M04 sube a 0,02000 kWh/pieza (+20 %): mantiene unos 2 kWh en la hora, pero produce 100 piezas en lugar de 120 porque durante 10 minutos consumió energía sin producir. M05 y M06 también pierden 20 piezas, pero con la potencia a cero, así que su energía diaria baja (unos 0,35 kWh) y su intensidad horaria no empeora.

- **Interpretación:** el consumo improductivo es el único escenario con coste energético evitable. Las paradas reducen la producción, pero no el rendimiento por pieza.
- **Limitación:** la intensidad usa piezas correctas como denominador. Es una media horaria de muestras de potencia, no una medición de un contador eléctrico.

### H4 · La ausencia de datos no es una parada

![Cobertura](figuras/h4_cobertura.png)

Solo un sensor no alcanza el 100 % de cobertura: M03·temperatura, con 1430/1440 muestras (99,31 %) por un hueco de 10 minutos (03:00–03:10Z). La potencia y la producción de M03 en ese intervalo son normales. Por eso el sistema genera `missing_temperature`, no una parada ni una superación.

- **Interpretación:** separar «no sé» de «es cero» evita falsas paradas y falsas superaciones. Si se rellenara el hueco con ceros o con el último valor, se ocultaría el fallo de comunicación del sensor.
- **Limitación:** no se sabe la causa del hueco. La temperatura de M03 en esos 10 minutos es desconocida.

## 5. Verificación, rendimiento y coste

### 5.1 Pruebas

En el contenedor Docker, `pytest -q` ejecuta las 60 pruebas y todas pasan en 3,8 s.

| Grupo | Casos | Resultado |
|---|---:|---|
| Públicas del alumno (`test_alumno.py`) | 16 | Superadas |
| Propias (`test_propias.py`) | 24 | Superadas |
| Integración P01–P11 (`test_reference.py`) | 16 | Superadas |
| Infraestructura (`-m infra`) | 4 | Superadas |

Cada prueba propia documenta el error que detectaría. Ejemplos: comparación estricta en el rango físico, confundir el límite operativo con el físico, contar dos veces un reenvío con otro `event_id`, no recortar un segmento que cruza la hora, o agrupar por hora local en lugar de UTC.

### 5.2 Complejidad: lista frente a conjunto (RA1a)

Detección de duplicados en una secuencia de n + n/10 elementos. Se toma la mediana de 3 repeticiones:

| n | Lista (ms) | Conjunto (ms) | Factor |
|---:|---:|---:|---:|
| 1.100 | 3,27 | 0,033 | ×99 |
| 5.500 | 82,05 | 0,230 | ×357 |
| 11.000 | 282,89 | 0,415 | ×682 |

Con la lista, `in` es O(n), así que el recorrido completo es O(n²): multiplicar n por 10 multiplica el tiempo por unas 86. Con el conjunto, la búsqueda es O(1) amortizada y el total O(n): el tiempo crece unas 13 veces. Las dos variantes usan O(n) de memoria auxiliar, aunque el conjunto ocupa más por elemento. Las cifras se tomaron en un único entorno, sin aislar la carga del sistema. Muestran la tendencia, no constantes universales.

### 5.3 Formatos, motores y volumen

Mediciones tomadas en el contenedor Docker del proyecto (Docker Desktop en Windows; Python 3.12.9, pandas 2.2.3, pyarrow 19.0.1). El JSON original de cada medición está en `reports/evidencias/`.

**CSV frente a Parquet** (`scripts/benchmark.py`). Se mide la lectura y agregación de las 31.691 filas canónicas, con la mediana de 3 repeticiones en un subproceso nuevo cada vez:

| Formato | Tamaño | Tiempo (mediana) | RSS pico |
|---|---:|---:|---:|
| CSV | 7,24 MB | 87,2 ms | 129,9 MB |
| Parquet | 1,19 MB | 82,3 ms | 160,8 MB |

- **Tamaño:** Parquet ocupa 6,1 veces menos gracias a la compresión y la codificación por columnas. Esto confirma la hipótesis de 5–10 veces usada en el apartado 5.4.
- **Tiempo:** con este volumen las diferencias son mínimas (−6 %), porque el coste fijo de pandas domina.
- **Memoria:** el pico de memoria es mayor con Parquet porque se carga `pyarrow`.
- **Conclusión:** no puede afirmarse una ventaja universal de velocidad; sí una ventaja clara de almacenamiento.
- **Límites de la medición:** no se vació la caché del sistema y la memoria (RSS) incluye el intérprete y las bibliotecas.

**pandas frente a Spark** (`scripts/compare_spark.py`, Spark 4.0.3 en `local[2]`, 2 CPU y 3 GB):

| Repetición | pandas (s) | Spark (s) | Filas | Grupos |
|---:|---:|---:|---:|---:|
| 1 | 0,094 | 3,590 | 31.691 | 150 |
| 2 | 0,082 | 0,549 | 31.691 | 150 |
| 3 | 0,092 | 0,483 | 31.691 | 150 |

- **Equivalencia:** los resultados coinciden con `rtol=atol=1e-9`: 150 grupos (6 máquinas × 25 horas, incluida la muestra del instante final).
- **Arranque:** la sesión de Spark tardó 3,39 s, sin contar la primera consulta.
- **Tiempos:** incluso ya en caliente, Spark es entre 5 y 6 veces más lento que pandas. Planificar, serializar y llamar a `toPandas()` cuesta más que procesar 31.691 filas.
- **Conclusión:** la diferencia en la 1.ª repetición se debe al arranque de la JVM y a la compilación de las consultas. Spark solo compensaría con volúmenes que no caben en la memoria de un proceso o repartidos en varios nodos. `local[2]` no demuestra ventaja distribuida.

**Perfil de 100.000 observaciones** (`scripts/validate_volume.py --minutes 4600`):

| Fase | Tiempo | RSS pico |
|---|---:|---:|
| Generación | 9,96 s | 22,7 MB |
| Pipeline completo | 8,59 s | 423,9 MB |

- **Resultado:** 101.217 líneas leídas = 101.211 aceptadas + 1 duplicado + 5 rechazos. Coinciden exactamente con las 101.211 esperadas.
- **Comprobaciones superadas:** unicidad sensor/instante, seis episodios con sus límites, SHA256 de las fuentes intactos y Avro legible.
- **Tamaño:** la instantánea publicada ocupa 4,25 MB.
- **Escalado:** frente al perfil de 24 h (unas 3,2 veces más filas), el pipeline pasa de unos 2,0 s a 8,6 s. El crecimiento es algo superior al lineal porque cada ejecución relee y ordena todo el estado.
- **Proyección:** si la memoria escala igual, un millón de filas necesitaría unos 4 GB de RSS. Supera el límite de 3 GB del contenedor Spark y conviene medirlo antes de afirmarlo. Por eso no se ejecutó el perfil de un millón en este equipo; queda como siguiente paso.

### 5.4 Estimación de almacenamiento y coste (hipótesis explícitas)

**Hipótesis:**
- 6 máquinas y 22 sensores a 1 muestra por minuto.
- Unos 200 bytes por evento en JSONL.
- Ratio CSV/Parquet de 6,1, medido en el apartado 5.3; el JSONL es algo mayor que el CSV.

| Escala | Eventos/día | JSONL/día | JSONL/año | Parquet/año (estimado) |
|---|---:|---:|---:|---:|
| Demo (22 sensores) | 31.680 | ~6,3 MB | ~2,3 GB | 0,2–0,5 GB |
| Planta ×10 (220 sensores, 1/min) | 316.800 | ~63 MB | ~23 GB | 2–5 GB |
| Planta ×10 a 1 Hz | 19 M | ~3,8 GB | ~1,4 TB | 140–280 GB |

Hasta la segunda fila, un solo servidor con PostgreSQL y Parquet en disco local es suficiente, con un coste del orden de un equipo de oficina y sin servicios de pago. A 1 Hz la ingesta y el histórico justifican particionar por fecha y máquina, comprimir y valorar un motor distribuido o almacenamiento de objetos. Esas cifras son estimaciones, no mediciones.

## 6. Limitaciones y siguiente iteración

- **Simulador:** valores casi constantes, escenarios aislados de 3–10 minutos, sin turnos ni ruido realista. Los umbrales no se han calibrado con datos reales.
- **Reglas:** son umbrales fijos. No hay histéresis ni combinación de variables, y no confirman fallos mecánicos.
- **Energía:** es la integración de muestras de potencia, no la lectura de un contador. Los huecos reducen la cobertura y los kWh pueden quedar subestimados.
- **Procesamiento:** pandas carga en memoria la telemetría canónica completa en cada ejecución. El estado previo se relee entero.
- **Spark:** se ejecuta en modo local. No demuestra escalabilidad distribuida.

**Decisiones previas a conectar una planta real:**
1. Validar unidades y límites físicos y operativos con mantenimiento, y versionar el catálogo.
2. Acordar con los sistemas de origen la política de conflictos (¿primera gana o fuente autorizada?) y la retención de la cuarentena.
3. Definir la ventana de llegada tardía y cuándo se considera cerrada una hora.
4. Sincronizar los relojes (NTP) y fijar la zona horaria de cada fuente.
5. Contar con medición eléctrica real (kWh de contador) para validar la integración.
6. Establecer seguridad y credenciales fuera de `.env`, copias de seguridad del volumen PostgreSQL y monitorización del pipeline.

## 7. Fuentes, ayudas y aportaciones

- Plantilla y herramientas del profesor: `github.com/iesataulfoargentasor/industrialdata-ut1-guiado`.
- Documentación oficial de pandas, PySpark, Apache Parquet y Apache Avro.
- Uso de IA: declarado en `docs/AYUDAS.md`, con el alcance y las comprobaciones realizadas.
- Decisiones: `docs/decisiones.md`. Registro de trabajo: `CONTRIBUTING.md` y el historial de commits.

## Anexo A · Reproducción

```console
cp .env.example .env
docker compose build pipeline
docker compose up -d --wait db dashboard
docker compose run --rm pipeline python -m pytest -q -m infra
docker compose run --rm simulator
docker compose run --rm pipeline
docker compose run --rm pipeline python -m pytest -q
docker compose run --rm pipeline python scripts/hallazgos.py
docker compose run --rm pipeline python scripts/maths.py
docker compose run --rm pipeline python scripts/benchmark.py
docker compose --profile spark build spark && docker compose --profile spark run --rm spark
```

Panel: `http://localhost:8503`. Vídeo (3 min 26 s): `Video_IndustrialData_Asier_Nunez_Correa.mp4`, adjunto en la entrega de Moodle.
