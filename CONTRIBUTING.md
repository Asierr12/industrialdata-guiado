# Organización del trabajo individual

Cada alumno desarrolla el proyecto completo en un repositorio de su propia cuenta. Completa el nombre, las fechas y los enlaces de tu trabajo. No se exige reparto ni rotación de tareas entre compañeros.

1. Abre una issue por tarea relevante, con hito, prioridad y criterio de cierre.
2. Crea una rama breve, por ejemplo `h3-validacion-unidades`.
3. Realiza cambios acotados y commits que expliquen su propósito.
4. Ejecuta las pruebas relacionadas y conserva las evidencias.
5. Puedes abrir una pull request en tu propio repositorio para registrar tu revisión: explica qué cambió y cómo lo comprobaste. No necesitas la aprobación de un compañero.
6. Integra los cambios comprobados y actualiza la documentación.

## Antes de integrar

- Comprueba el requisito y documenta cómo reproducir el resultado.
- No subas `.env` ni históricos de `data/`.
- Usa muestras sintéticas pequeñas con procedencia y parámetros.
- Sustituye los casos omitidos por pruebas reales, no por éxitos vacíos.
- Mantén separados detector y escenarios esperados del simulador.
- Declara fuentes y ayudas utilizadas, incluida IA, y qué has verificado.
- Comprueba permisos y licencias de los recursos externos antes de publicar.

## Registro de trabajo

| Fecha | Tarea y decisión | Issue / PR / commit | Comprobación realizada | Qué puedo explicar |
|---|---|---|---|---|
| 30/11/2026 | Crear el repositorio desde la plantilla y explorar las fuentes (H1) | commit inicial | Conjuntos de máquinas, claves y cardinalidades en `docs/modelo_y_contrato.md` | Relación sensor→máquina (función) y máquina→sensor (no función) |
| 30/11/2026 | A1 validación y A2 duplicados/conflictos | commit «A1–A6» | `pytest -k "A1 or A2"` y pruebas propias | Diferencia entre rango físico y operativo; política «primera gana» |
| 30/11/2026 | A3–A6 reglas, energía e intensidad | commit «A1–A6» | `pytest -m integracion` (16 casos) | Diferencia entre kW y kWh; por qué desconocido ≠ 0 |
| 30/11/2026 | A7 pandas/Spark y experimentos | commit «A7» | `test_A7_*`, `compare_spark.py` | Por qué Spark local no demuestra escalabilidad |
| 30/11/2026 | Hallazgos, documentación e informe | commits de documentación | Cifras contrastadas con `snapshots/` | Los cuatro hallazgos y sus limitaciones |

Debes poder explicar el flujo completo. El número de commits no mide por sí solo el aprendizaje. Entrega al profesor la URL de tu repositorio y dale acceso si es privado.
