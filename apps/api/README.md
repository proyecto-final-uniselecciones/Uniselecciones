# UniSelecciones API

API REST de UniSelecciones en FastAPI. Conecta al nodo PostgreSQL seleccionado
por `APP_REGION_NODO`, informa el estado real de la base de datos y autentica
usuarios con contraseña Argon2id. El inicio de sesión devuelve un JWT firmado
con HS256.

## Requisitos

- Python 3.11 o posterior.
- Docker Desktop con iniciado el nodo regional configurado.
- Esquema y usuarios demo aplicados en PostgreSQL (consulta `../../db/README.md`).
- Archivo `.env` en la raíz del repositorio con credenciales PostgreSQL,
  `API_DB_USER`, `API_DB_PASSWORD` y una clave `JWT_SECRET` aleatoria de al
  menos 32 caracteres.

## Preparar el entorno en Windows (PowerShell)

Desde la raíz del repositorio:

```powershell
Set-Location apps/api
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python scripts/configure_db_login.py
```

`configure_db_login.py` usa la cuenta administradora local para crear o
actualizar `API_DB_USER` y concederle el rol de mínimos privilegios `u_api`.
La API usa esa cuenta; no se conecta como superusuario.

`APP_REGION_NODO` selecciona el nodo local. Con `AGS` usa `PG_AGS_PORT`; con
`JAL`, `PG_JALISCO_PORT`; con `ZAC`, `PG_ZACATECAS_PORT`. Cada nodo debe tener
el esquema y el catálogo replicado aplicados antes de apuntar la API a esa
región. El auto-registro rechaza universidades que no pertenezcan al nodo
activo, para evitar guardar la cuenta en una región distinta a sus datos.

Si aún no definiste las claves locales, genera valores y guárdalos como
`JWT_SECRET` y `API_DB_PASSWORD` en el `.env` raíz:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Ejecutar

```powershell
python -m uvicorn uniselecciones_api.main:app --reload
```

- Salud de API y PostgreSQL: <http://127.0.0.1:8000/health>
- Documentación interactiva: <http://127.0.0.1:8000/docs>
- Esquema OpenAPI: <http://127.0.0.1:8000/openapi.json>
- Documentación alternativa: <http://127.0.0.1:8000/redoc>

`GET /health` devuelve `database: "connected"` si PostgreSQL responde y HTTP
503 con `database: "disconnected"` cuando no puede consultar la base.

## Inicio de sesión

La ruta `POST /auth/login` recibe JSON y devuelve el perfil público y un token
de acceso:

```json
{
  "email": "al999901@edu.uaa.mx",
  "password": "UniDemo#2026"
}
```

Para probar las tres cuentas sintéticas locales:

| Correo | Rol | Contraseña |
|---|---|---|
| `al999901@edu.uaa.mx` | institución | `UniDemo#2026` |
| `al999902@edu.uaa.mx` | entrenador | `UniDemo#2026` |
| `al999903@edu.uaa.mx` | jugador | `UniDemo#2026` |

El correo no existe y la contraseña incorrecta producen la misma respuesta
401. No se devuelve el hash ni se registra la contraseña. Los tokens vencen
según `ACCESS_TOKEN_MINUTES` (60 por defecto).

El auto-registro usa `POST /auth/register` con `nombre_completo`, `email`,
`password`, `id_univ` y `rol: "institucion"`. Entrenadores y jugadores no se
registran por su cuenta: la institución los crea desde su panel y la API envía
una contraseña temporal al correo registrado. En el primer inicio de sesión,
la app les exige cambiarla con `POST /auth/change-password`; mientras no la
cambien, la API bloquea las demás rutas autenticadas. El restablecimiento de
clave también envía una contraseña temporal nueva.

### Correo de desarrollo

El perfil local de Docker incluye Mailpit. Inícialo con `docker compose up -d`
desde la raíz del repositorio; luego revisa los correos capturados en
`http://127.0.0.1:8025`. El servidor SMTP local usa `127.0.0.1:1025`. Mailpit
solo captura mensajes para pruebas y no los entrega a buzones reales.

Para enviar correos reales, configura en el `.env` ignorado por Git un servidor
SMTP con credenciales del proveedor: `MAIL_SMTP_HOST`, `MAIL_SMTP_PORT`,
`MAIL_SMTP_USERNAME`, `MAIL_SMTP_PASSWORD`, `MAIL_SMTP_STARTTLS` o
`MAIL_SMTP_SSL`, y `MAIL_FROM_ADDRESS`. No guardes contraseñas SMTP en el código
ni las subas al repositorio. Si SMTP no está disponible, el alta se revierte y
la API informa que no pudo enviar el correo.

Para UAA, los jugadores que da de alta la institución usan `al` + seis dígitos
`@edu.uaa.mx`. El catálogo se consulta con `GET /universidades` o se filtra por
estado, por ejemplo `GET /universidades?region=JAL`.

## Paneles por rol

Las rutas siguientes requieren `Authorization: Bearer <token>` y validan el rol
en la API, además de limitar las filas a la universidad o selección del usuario:

- `GET /workspace`: resumen para institución, entrenador o jugador.
- `GET /workspace/partidos/{id}`: resultado y estadísticas de un partido que
  pertenece a una selección visible para el usuario autenticado.
- Institución: `GET /institucion/gestion`, `POST /institucion/entrenadores`,
  `POST /institucion/jugadores`, `PATCH /institucion/cuentas/{id}` y
  `POST /institucion/cuentas/{id}/restablecer-clave`.
- Entrenador: `GET /entrenador/catalogos`, `POST /entrenador/entrenamientos`,
  `POST /entrenador/rutinas`, `POST /entrenador/lesiones`,
  `PATCH /entrenador/lesiones/{id}/recuperacion` y
  `PUT /entrenador/partidos/{id}/resultado`.
- Jugador: `POST /jugador/entrenamientos/{id}/checkin`.

La matrícula y los datos personales del jugador se cifran antes de guardarlos.
La contraseña temporal se envía al correo del usuario y no se devuelve en la
respuesta de la API.

El calendario de Flutter obtiene sus partidos desde `GET /workspace`. El detalle
consulta `GET /workspace/partidos/{id}`; la API limita el resultado y las
estadísticas a las selecciones del usuario, y devuelve 404 para partidos ajenos.

### Analítica institucional

El panel de institución consulta `GET /institucion/analitica`. La API genera tres
gráficas Matplotlib a partir de las estadísticas y los marcadores de partidos
finalizados en PostgreSQL, filtrados por la universidad de la sesión. Las imágenes
se generan en memoria y no se insertan datos de muestra. Al registrar jugadores,
estadísticas o resultados, usa el botón de actualizar gráficas para consultar los
valores nuevos. Si aún no hay datos finalizados, la gráfica muestra ese estado.

## Acceso transaccional a PostgreSQL y MongoDB

`connect_db()` en `src/uniselecciones_api/core/database.py` usa psycopg 3,
compatible con DB-API 2.0. Cada operación debe estar delimitada por
`with connect_db() as connection:`; psycopg confirma al salir normalmente,
hace rollback si una excepción abandona el bloque y cierra la conexión.
`tests/test_database.py` comprueba ambos casos.

La API usa PyMongo para comprobar la integración con MongoDB. Configura en el
`.env` raíz `MONGO_HOST`, `MONGO_PORT`, `MONGO_DATABASE` y `MONGO_TIMEOUT_MS`.
En el entorno local, las credenciales se toman de
`MONGO_INITDB_ROOT_USERNAME` y `MONGO_INITDB_ROOT_PASSWORD`, las mismas que usa
el servicio `mongo` de Compose. Se pueden reemplazar con
`MONGO_API_USERNAME` y `MONGO_API_PASSWORD`; esa cuenta debe tener rol
`readWrite` sobre `MONGO_DATABASE`.

Con MongoDB iniciado (`docker compose up -d mongo`) y un JWT de institución,
comprueba lectura y escritura mediante:

```powershell
$headers = @{ Authorization = "Bearer <JWT_DE_INSTITUCION>" }
Invoke-RestMethod -Uri http://127.0.0.1:8000/institucion/integraciones/mongodb/verificar `
  -Method Post -Headers $headers
```

La respuesta correcta enumera las operaciones `write`, `read` y `delete`. La
ruta crea un documento sintético con identificador aleatorio, lo lee y lo
elimina; no almacena estadísticas, información personal ni datos médicos. Si
MongoDB no responde o las credenciales no permiten leer/escribir, la ruta
devuelve HTTP 503 con un mensaje genérico. Solo una institución autenticada
puede ejecutarla.

Las pruebas reproducibles, que no necesitan detener el MongoDB local, se
ejecutan desde `apps/api`:

```powershell
python -m pytest tests/test_database.py tests/test_mongo.py tests/test_mongo_diagnostics.py
```

Los casos unitarios cubren el ciclo de transacción PostgreSQL, escritura,
lectura y limpieza MongoDB, el servicio ausente y la autorización por rol. La
prueba real de lectura/escritura se realiza con el comando HTTP anterior.
Consulta la [documentación oficial de PyMongo](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/connect/)
y su guía de [operaciones CRUD](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/crud/).
La evidencia de pruebas automatizadas y de integración está en
[`docs/evidencias/issue-41.md`](../../docs/evidencias/issue-41.md).

## Limpiar exportaciones CSV y JSON

`src/uniselecciones_api/core/data_cleaning.py` y el comando
`scripts/clean_player_export.py` limpian exportaciones de jugadores
seudonimizados. Aceptan CSV o una lista JSON y escriben CSV o JSON sin conectar
a PostgreSQL. Abren archivos con administradores de contexto y codificación
UTF-8 (aceptan BOM de Excel en la entrada). El resultado solo conserva las
columnas permitidas: `id_univ`, `id_seleccion`, `seudonimo`, `posicion`,
`numero`, `disponible` y `region`.

Pandas organiza las filas en un `DataFrame` y normaliza en bloque los espacios
del seudónimo, la posición y la región. Después se validan los tipos, rangos y
catálogos por fila para reportar con precisión los descartes sin exponer sus
valores. La limpieza se realiza en memoria y no escribe ni modifica registros
de PostgreSQL o MongoDB.

Además convierte identificadores y número a enteros, acepta valores
`sí/no`, `true/false` o `1/0`, y pasa la región a mayúsculas. Descarta filas con
campos faltantes, identificadores no positivos, dorsales fuera de 0–99, posición
o región desconocida, tipos incorrectos o valores sobrantes sin encabezado.
Informa el número de fila y la causa, pero no imprime sus valores. Un archivo de
entrada vacío genera una salida vacía válida; JSON mal formado, CSV con
encabezados requeridos ausentes o filas CSV sintácticamente mal formadas
producen un error antes de crear la salida.

Desde la raíz del repositorio, después de preparar el entorno virtual:

```powershell
python apps/api/scripts/clean_player_export.py `
  apps/api/tests/fixtures/data_cleaning/jugadores_demo.csv `
  apps/api/data/cleaned/jugadores_limpios.json
```

La salida solicitada se crea en `apps/api/data/cleaned/`, carpeta ignorada por
Git. Las pruebas automatizadas escriben sus resultados en el directorio
temporal aislado de `pytest` (`tmp_path`), que se elimina al terminar. Ejecuta
las pruebas desde `apps/api`:

```powershell
python -m pytest tests/test_data_cleaning.py
```

La evidencia del issue está en
[`docs/evidencias/issue-42.md`](../../docs/evidencias/issue-42.md).

## Diseño orientado a objetos, tipado y SOLID

Ejemplos verificables en el código:

- **Encapsulamiento y clases:** `core/data_cleaning.py` presenta resultados
  tipados con `RejectedRow` y `CleaningReport`; `PlayerExportHandler` encapsula
  las diferencias de lectura y escritura de cada formato. `core/config.py`
  agrupa la configuración en `Settings`, con atributos congelados.
- **Herencia:** `schemas/auth.py` declara `RegisterRequest(LoginRequest)` y
  reutiliza las credenciales y su validador antes de agregar los campos del
  registro institucional.
- **Polimorfismo:** `core/data_cleaning.py` define el contrato abstracto
  `PlayerExportHandler`. `JsonPlayerExportHandler` y `CsvPlayerExportHandler`
  implementan `read()` y `write()`. `clean_file()` usa el contrato común para
  convertir entre formatos sin duplicar validación, normalización ni el flujo
  de salida.
- **Anotaciones de tipos:** el contrato de los handlers y las funciones públicas
  `clean_file(input_path: Path, output_path: Path) -> CleaningReport` y
  `main() -> int` declaran los tipos de parámetros y resultados.

La implementación aplica estos principios SOLID en el alcance del proceso de
exportaciones: responsabilidad única al separar lectura por formato,
normalización y presentación CLI; abierto/cerrado al agregar formatos mediante
una implementación del contrato y su registro; sustitución de Liskov porque
CSV y JSON cumplen el mismo contrato; segregación de interfaces con solo las
operaciones de lectura y escritura que ambos formatos necesitan; e inversión
de dependencias porque `clean_file()` depende de `PlayerExportHandler` y no de
los lectores concretos. Las pruebas de
`tests/test_data_cleaning.py` verifican la herencia del contrato y la limpieza
con conversiones CSV→JSON y JSON→CSV:

```powershell
python -m pytest tests/test_data_cleaning.py
```

La evidencia de rutas, ejemplos, decisiones y resultados está en
[`docs/evidencias/issue-43.md`](../../docs/evidencias/issue-43.md).

## Probar desde Flutter

Inicia esta API primero en una terminal y, en otra, desde la raíz:

```powershell
Set-Location apps/mobile
flutter pub get
flutter run -d chrome
```

La aplicación web y Windows usan `http://127.0.0.1:8000` por defecto. La API
permite CORS solo desde `localhost` y `127.0.0.1` en HTTP para desarrollo local.
Para el teléfono físico, configura la URL de la IP del equipo que ejecuta la API
mediante `--dart-define=API_BASE_URL=http://<ip-del-equipo>:8000` y expón Uvicorn
solo en la red de desarrollo. En producción se requiere HTTPS.

## Estilo

El proyecto usa Ruff con reglas compatibles con PEP 8. Desde esta carpeta:

```powershell
ruff check src
ruff format --check src
```
