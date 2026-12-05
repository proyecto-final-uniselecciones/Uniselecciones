# Evidencia del issue #41: PostgreSQL transaccional y MongoDB

**Fecha:** 2026-12-04 (hora local de Aguascalientes)

**Rama:** `issue-41-python-postgres-mongodb`
**Entorno:** Windows, Python 3.13.7; MongoDB local de Docker Compose y PostgreSQL temporal desechable

## Comprobaciones automatizadas

Desde `apps/api`, con el entorno virtual y las variables del `.env` raíz:

- `ruff check src tests scripts`: correcto.
- `bandit -r src -ll`: sin hallazgos.
- `pytest --cov=uniselecciones_api --cov-report=term-missing --cov-fail-under=60`: 82 pruebas aprobadas, 1 omitida y 66.44% de cobertura. Las pruebas añadidas comprueban el cierre normal/error de la conexión, el ciclo de escritura/lectura/eliminación en MongoDB, errores del servicio y autorización exclusiva de institución.

## PostgreSQL real

Se usó un contenedor PostgreSQL temporal, aislado y con puerto local propio. Una fila sintética insertada dentro de `connect_db()` persistió al salir normalmente del bloque. En otra transacción se insertó una segunda fila y se lanzó una excepción deliberada; al abrir una conexión nueva, esa fila no existía y la primera seguía presente. La tabla de prueba se eliminó y el contenedor temporal se detuvo. No se modificaron las bases de datos de desarrollo.

## MongoDB real

Con el MongoDB local disponible se llamó a `POST /institucion/integraciones/mongodb/verificar` mediante FastAPI TestClient y un usuario institucional de prueba, dejando activa la conexión PyMongo real. Resultado: HTTP 200 y operaciones `write`, `read` y `delete`. La ruta escribe un documento sintético con identificador aleatorio, lee el mismo documento y exige eliminarlo antes de responder éxito. La respuesta no contiene credenciales. La suite también simula el servicio ausente y comprueba HTTP 503 con mensaje genérico, además de verificar que otros roles reciben HTTP 403.

El servicio no almacena estadísticas ni datos personales o médicos. Para repetir la verificación en un entorno local, consulta la sección «Acceso transaccional a PostgreSQL y MongoDB» de `apps/api/README.md`.
