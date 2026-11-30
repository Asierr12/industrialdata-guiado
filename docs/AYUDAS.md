# Declaración de ayudas, incluida la IA

Alumno: Asier Núñez Correa · Trabajo individual IndustrialData (UT1 · SBD · RA1)

## Código proporcionado por el profesor (no es aportación propia)

Infraestructura Docker y PostgreSQL, `generate.py`, `catalog.py`, `common.py`, `ingest.py`, `analyze.py`, `run.py`, `dashboard/app.py`, `scripts/` (salvo `scripts/hallazgos.py`), `tests/test_infra.py`, `tests/test_reference.py`, `tests/test_alumno.py` y la plantilla de documentación.

## Uso de inteligencia artificial

He utilizado un asistente de IA (Claude, de Anthropic) en este trabajo. Declaro su alcance:

| Parte | Qué hizo la IA | Qué comprobé / qué puedo explicar |
|---|---|---|
| `alumno.py` (A1–A6) | Redactó la implementación a partir de los contratos de `docs/GUIA.md` | Pruebas públicas A1–A6 y 16 pruebas de integración en verde; reglas explicadas en `docs/decisiones.md` |
| `experimentos.py` (A7) | Redactó las agregaciones pandas y Spark | `test_A7_*`; equivalencia Spark con `scripts/compare_spark.py` |
| `tests/test_propias.py` | Propuso 24 casos con el error que detecta cada uno | Ejecución de las pruebas |
| `scripts/hallazgos.py`, documentación e informe | Generó tablas, figuras y borradores | Contraste de cada cifra con los ficheros de `snapshots/` y `reports/` |
| Vídeo de presentación | Montó el vídeo con subtítulos y marcas a partir de capturas reales del panel en ejecución y de la salida real de Docker en mi equipo | Las cifras del vídeo coinciden con `reports/evidencias/` |

Errores o limitaciones detectados al verificar: el entorno donde se redactó el código no tenía `pyarrow`, `fastavro` ni `pyspark`; por eso las pruebas y las mediciones de formatos, Spark y volumen se repitieron en el contenedor Docker de mi ordenador (60 pruebas superadas). Solo se publican los tiempos medidos allí (`reports/evidencias/`).

<!-- Asier: revisa esta tabla y añade qué has comprobado tú personalmente antes de entregar. -->
