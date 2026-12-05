# Evidencia del issue #43: POO, tipado y principios SOLID

**Fecha:** 2026-12-04 (hora local de Aguascalientes)
**Rama:** `issue-43-python-oop-solid`
**Base:** `develop`, después de integrar el PR #58.

## Ejemplos verificables

- `apps/api/src/uniselecciones_api/core/data_cleaning.py` contiene el contrato
  abstracto `PlayerExportHandler` y las implementaciones
  `CsvPlayerExportHandler` y `JsonPlayerExportHandler`. Cada una redefine
  `read()` y `write()`; `clean_file()` invoca ambos formatos mediante el mismo
  contrato. La normalización se mantiene en una sola ruta compartida.
- `apps/api/src/uniselecciones_api/core/data_cleaning.py` define los modelos de
  resultado `RejectedRow` y `CleaningReport` como dataclasses tipadas.
- `apps/api/src/uniselecciones_api/core/config.py` agrupa configuración en la
  dataclass congelada `Settings`.
- `apps/api/src/uniselecciones_api/schemas/auth.py` muestra herencia de modelos:
  `RegisterRequest(LoginRequest)` reutiliza credenciales y validación de correo
  y añade los campos de registro institucional.
- `PlayerExportHandler.read`, `PlayerExportHandler.write`,
  `clean_file(input_path: Path, output_path: Path) -> CleaningReport` y el CLI
  `main() -> int` tienen anotaciones de tipos en sus interfaces.

## SOLID aplicado

- **SRP:** los handlers leen/escriben; las funciones de limpieza validan y
  normalizan; el CLI presenta el resumen.
- **OCP:** un formato nuevo agrega una subclase y un registro sin duplicar la
  validación ni reescribir el flujo principal.
- **LSP:** las implementaciones CSV y JSON son sustituibles mediante el contrato
  abstracto; las pruebas ejercitan conversiones en ambas direcciones.
- **ISP:** el contrato expone solo `read()` y `write()`, operaciones que ambos
  formatos admiten.
- **DIP:** `clean_file()` trabaja con `PlayerExportHandler`; el mapeo de
  extensiones elige las implementaciones concretas.

## Verificación

- `pytest tests/test_data_cleaning.py`: 17 pruebas aprobadas, incluyendo la
  herencia del contrato y lectura/escritura CSV/JSON.
- `ruff check src tests scripts`: correcto.
- `bandit -r src -ll`: sin hallazgos.
- Suite completa: 99 pruebas aprobadas, 1 omitida y 69.29% de cobertura.
