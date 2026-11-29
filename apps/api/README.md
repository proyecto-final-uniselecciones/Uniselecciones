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

### Envío real con Resend

El backend ya se conecta mediante SMTP genérico; no necesita el SDK de Resend ni
cambios en Flutter. Para activar el envío real:

1. Crea una cuenta del equipo en Resend y agrega un dominio que el equipo pueda
   administrar. No uses un dominio `edu.uaa.mx` u otro institucional sin permiso
   de quien administra su DNS.
2. Agrega en el proveedor del dominio los registros DNS que Resend indique y
   espera a que marque el dominio verificado. Configura SPF y DKIM; agrega también
   DMARC para mejorar autenticación y monitorear el correo.
3. Crea una API key para envío. Guárdala en el `.env` ignorado por Git o en el
   gestor de secretos del servidor donde se despliegue la API. No la pongas en
   Flutter, en `.env.example`, ni en GitHub.
4. Reemplaza los valores locales de Mailpit en el `.env` raíz por estos valores.
   Cambia `dominio-verificado.example` por el dominio verificado y pega la API
   key únicamente en `MAIL_SMTP_PASSWORD`:

```dotenv
MAIL_SMTP_HOST=smtp.resend.com
MAIL_SMTP_PORT=465
MAIL_SMTP_USERNAME=resend
MAIL_SMTP_PASSWORD=reemplazar_con_la_api_key_de_resend
MAIL_SMTP_STARTTLS=false
MAIL_SMTP_SSL=true
MAIL_SMTP_TIMEOUT_SECONDS=10
MAIL_FROM_ADDRESS=cuentas@dominio-verificado.example
MAIL_FROM_NAME=UniSelecciones
```

5. Reinicia la API y crea una cuenta de prueba desde el panel de institución,
   usando un buzón real al que tengas acceso. Confirma la recepción y revisa el
   registro del mensaje en el panel de Resend; si no aparece en la bandeja de
   entrada, revisa también spam.

Para volver a pruebas sin enviar correos reales, restaura la configuración local
de Mailpit. Que Resend acepte un mensaje no garantiza que cada proveedor lo deje
en la bandeja principal: también influyen los registros DNS y la reputación del
dominio.

Para UAA, los jugadores que da de alta la institución usan `al` + seis dígitos
`@edu.uaa.mx`. El catálogo se consulta con `GET /universidades` o se filtra por
estado, por ejemplo `GET /universidades?region=JAL`.

## Paneles por rol

Las rutas siguientes requieren `Authorization: Bearer <token>` y validan el rol
en la API, además de limitar las filas a la universidad o selección del usuario:

- `GET /workspace`: resumen para institución, entrenador o jugador.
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
