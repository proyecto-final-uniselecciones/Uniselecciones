# Evidencia del issue #42: lectura y limpieza de CSV/JSON

**Fecha:** 2026-12-04 (hora local de Aguascalientes)
**Rama:** `issue-42-json-csv-cleaning`
**Base:** `develop`, después de integrar el PR #57.

## Alcance y datos usados

Se agregó un proceso reutilizable para exportaciones de jugadores
seudonimizados. Solo conserva identificadores, seudónimo, posición, dorsal,
disponibilidad y región permitidos por el esquema. No consulta ni modifica
PostgreSQL y no se usaron cuentas, nombres ni datos personales reales. La salida
se escribe a la ruta indicada; los ejemplos locales usan
`apps/api/data/cleaned/`, carpeta excluida de Git.

## Pruebas automatizadas

Desde `apps/api`, con el entorno virtual:

- `python -m pytest tests/test_data_cleaning.py`: 16 pruebas aprobadas; cubren
  lectura/escritura JSON y CSV, conversión entre formatos, normalización,
  campos extra, tipos y valores inválidos, archivos vacíos y formatos mal
  formados.
- `ruff check src tests scripts`: correcto.
- `bandit -r src -ll` y `bandit -r scripts/clean_player_export.py -ll`: sin
  hallazgos.
- Suite completa con cobertura: 98 aprobadas, 1 omitida y 69.02% de cobertura
  global (supera el mínimo de CI del 60%).

## Ejecución del comando

Se procesó el fixture sintético
`apps/api/tests/fixtures/data_cleaning/jugadores_demo.csv`: 2 filas leídas, 1
válida y 1 descartada por seudónimo vacío. Se convirtió a JSON y después a CSV;
el segundo paso leyó 1 fila y conservó 1. Ambos resultados quedaron en la
carpeta local ignorada por Git y usan solo datos de ejemplo.
