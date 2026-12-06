# Despliegue público de UniSelecciones

La configuración de `docker-compose.deploy.yml` publica FastAPI y Flutter Web
por HTTPS y conserva PostgreSQL y MongoDB dentro de la red privada de Docker.
Está preparada para una VPS Linux con Docker Compose, una IP pública fija y dos
subdominios apuntando a esa IP:

- `API_DOMAIN`: subdominio para la API.
- `WEB_DOMAIN`: subdominio para Flutter Web.

El perfil despliega el nodo AGS y MongoDB en el mismo host. No expone los puertos
de las bases de datos al exterior. La integración de los tres nodos regionales
y la VPN debe desplegarse en infraestructura separada y validarse aparte.

## Antes de subir

1. Crea una VPS Linux con Docker Compose y permite tráfico entrante únicamente
   en SSH, HTTP (80) y HTTPS (443). Conserva 5432 y 27017 cerrados al exterior.
2. Configura registros DNS `A` para `API_DOMAIN` y `WEB_DOMAIN`, ambos dirigidos
   a la IP pública de la VPS.
3. Los secretos locales y credenciales compartidos durante la configuración
   deben reemplazarse antes de publicar. Si se conservarán filas cifradas de la
   base actual, la rotación de `APP_CRIPTO_KEY` y `APP_MATRICULA_KEY` requiere
   descifrar y volver a cifrar los datos antes de cambiar las claves. Si se
   inicia una base nueva y vacía, genera claves nuevas.
4. En el servidor, copia `.env.production.example` como `.env.production` y
   genera contraseñas y claves aleatorias nuevas. Nunca subas ese archivo.
5. Genera los certificados del PostgreSQL AGS con el procedimiento de
   `scripts/generate_postgres_tls.sh` o `.ps1`; el despliegue monta solo la CA
   pública en la API.
6. Inicializa el esquema de PostgreSQL según `db/README.md`. El usuario
   `MONGO_API_USERNAME` se crea con permisos `readWrite` en la base analítica
   al inicializar un volumen MongoDB vacío.

## Construir Flutter Web

Haz el build con la URL HTTPS final de la API; Flutter incorpora esa dirección
en el cliente:

```powershell
Set-Location apps/mobile
flutter pub get
flutter build web --release --dart-define=API_BASE_URL=https://api.example.com
Set-Location ../..
```

Reemplaza `api.example.com` por el valor real de `API_DOMAIN`.

## Levantar API, web y proxy HTTPS

Desde la raíz del repositorio, después de completar `.env.production` y
`apps/mobile/build/web`:

```powershell
docker compose --env-file .env.production --profile ags --profile deploy `
  -f docker-compose.yml -f docker-compose.deploy.yml up -d --build
```

Caddy solicita y renueva certificados HTTPS para ambos subdominios. Verifica
`https://api.example.com/health` y `https://app.example.com`; reemplaza los
dominios de ejemplo por los configurados.

Para Android y Windows, recompila con el mismo `API_BASE_URL` HTTPS para que las
aplicaciones instaladas funcionen fuera de la red local y sin USB. No publiques
la URL HTTP local ni credenciales de base de datos dentro del cliente Flutter.

## Alcance

Este compose no crea una VPS, DNS ni una cuenta del proveedor. Tampoco migra los
datos existentes: el proveedor, host/IP, DNS y decisión de conservar o iniciar
sin datos deben definirse antes de ejecutar el despliegue remoto.
