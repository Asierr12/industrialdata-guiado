# Registro de decisiones

Autor: Asier Núñez Correa. Cada decisión enlaza la prueba que la comprueba.

## D-001 · Validar contra el rango físico, no contra el operativo (A1)

- Problema: un valor de 90 °C supera el límite operativo (80) pero es físicamente posible (máx. 200).
- Alternativas: rechazar todo lo que supere el operativo / rechazar solo lo físicamente imposible.
- Decisión: rechazar solo fuera de `[physical_min, physical_max]` (inclusivo); el operativo genera incidencia en A3.
- Consecuencia: una medición anómala válida se conserva y es la evidencia del episodio S03.
- Comprobación: `test_A1_valid_high_temperature`, `test_A1_superacion_operativa_se_conserva`, `test_A1_limites_fisicos_inclusivos`.

## D-002 · Booleanos y textos no son valores numéricos (A1)

- Problema: en Python `True` es `int`; `"70"` podría convertirse.
- Decisión: aceptar solo `numbers.Real` que no sea `bool`; no convertir textos. Motivo `numeric_value_required`.
- Comprobación: `test_A1_invalid[change2]`, `test_A1_motivos`.

## D-003 · La primera observación aceptada prevalece (A2)

- Problema: reenvíos y valores contradictorios para la misma clave `(sensor_id, timestamp_utc)`.
- Alternativas: última gana / media / primera gana con cuarentena del conflicto.
- Decisión: primera gana; mismo contenido de negocio → `duplicate` (aunque cambie `event_id` o recepción); valor distinto → `conflicting_value` a cuarentena. Comparación numérica (`70 == 70.0`).
- Consecuencia: la carga es idempotente y nunca se sustituye un valor en silencio.
- Comprobación: P02, `test_idempotence_and_late`, `test_A2_*`.

## D-004 · Igualdad al límite no es superación (A3)

- Decisión: `valor > límite` estricto, tal como fija el contrato.
- Comprobación: `test_A3_threshold` (80 con límite 80 → False).

## D-005 · Producción desconocida no es cero (A4)

- Problema: sin registro de producción no se sabe si la máquina paró.
- Decisión: solo se clasifica cuando `known_zero` es verdadero. Potencia > `idle_kw` → consumo improductivo; ≤ → parada, planificada o no según mantenimiento.
- Limitación: coincidir con mantenimiento no demuestra la causa de la parada.
- Comprobación: `test_A4_unknown_is_not_stop`, `test_A4_tabla_de_verdad_completa`.

## D-006 · Integración de energía con retención izquierda (A5)

- Decisión: cada segmento usa la potencia de su muestra izquierda; solo segmentos con 0 < Δt ≤ 1,5 cadencias; recorte a `[start, end)`; sin extrapolar la última muestra.
- Consecuencia: los huecos reducen la cobertura en lugar de inventar energía.
- Comprobación: P07, `test_A5_constant_and_gap`, `test_A5_segmento_cruza_limite_horario`, `test_A5_hueco_limite_1_5_cadencias`.

## D-007 · Intensidad solo cuando es evaluable (A6)

- Decisión: devolver `None` (no 0) si cobertura energética < 0,95, producción < 0,999999, hay intervalo cruzado o `units_ok ≤ 0`.
- Comprobación: P08, `test_A6_denominators`, `test_A6_cobertura_en_el_umbral`.

## D-008 · Misma agregación en pandas y Spark (A7)

- Decisión: filtrar `power`, truncar a hora UTC (`floor('h')` / `date_trunc` con sesión en UTC), media de muestras y recuento; ordenar por máquina y hora.
- Comprobación: `test_A7_pandas`, `test_A7_varias_maquinas_y_horas_con_zona`, `scripts/compare_spark.py` con `rtol=atol=1e-9`.

## Fuentes y ayudas

| Recurso / ayuda | URL o identificación | Uso concreto | Comprobación propia | Licencia |
|---|---|---|---|---|
| Plantilla del profesor | github.com/iesataulfoargentasor/industrialdata-ut1-guiado | Infraestructura, simulador, lectura, publicación, panel, scripts de medida | Ejecución de pruebas de infraestructura y de integración | uso docente |
| Documentación de pandas y PySpark | pandas.pydata.org, spark.apache.org/docs | `groupby`, `dt.floor`, `date_trunc`, `date_format` | Pruebas A7 | BSD / Apache 2.0 |
| Asistente de IA (Claude, Anthropic) | claude.ai | Ver `docs/AYUDAS.md` | Ver `docs/AYUDAS.md` | — |
