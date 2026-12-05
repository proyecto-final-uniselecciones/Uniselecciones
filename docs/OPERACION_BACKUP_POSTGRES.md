# Operación, respaldo y recuperación de PostgreSQL

Esta guía cubre los nodos PostgreSQL regionales AGS, Jalisco y Zacatecas del
entorno Docker Compose. Ejecuta los comandos desde la raíz del repositorio,
con Docker Desktop iniciado y un `.env` local completo. Usa las variables de
replicación y puertos documentadas en `.env.example`; el archivo `.env` no se
versiona.

Los ejemplos usan PowerShell y el perfil local. En un equipo regional, cambia
`--profile local` por `--profile ags`, `--profile jalisco` o
`--profile zacatecas`, según corresponda. No uses las contraseñas del ejemplo
en un entorno real.

## 1. Revisar disponibilidad y replicación

```powershell
py -3.13 scripts/postgres/operations.py status --region all
py -3.13 scripts/postgres/operations.py status --region ags
```

El comando comprueba que el primario responde como primario, que el standby
responde en recuperación, y consulta `pg_stat_replication` para verificar el
estado, la sincronización y el rezago de WAL en bytes y segundos. Una réplica
saludable debe aparecer como `streaming` y `sync`. Si un servicio no está
iniciado o no está sincronizando, el reporte lo identifica y el proceso termina
con código distinto de cero. No inicia, reinicia ni promueve nodos.

Antes de iniciar una réplica en una instalación existente, sigue la sección
“Standby y recuperación por región” del `README.md`. No borres volúmenes. En un
despliegue distribuido, verifica además la conectividad de VPN y las reglas de
firewall desde cada nodo; el estado local no sustituye esa validación externa.

## 2. Crear un respaldo lógico

Antes del respaldo, anuncia una ventana de mantenimiento y pausa las escrituras
en la base regional. El script compara los conteos de filas de todas las tablas
antes y después del `pg_dump` y aborta si cambiaron; esto detecta altas y bajas,
pero no puede detectar una actualización que conserve el mismo número de filas.

```powershell
py -3.13 scripts/postgres/operations.py backup --region ags
```

Por defecto, genera `backups/postgres/<base>-<region>-<fecha>.dump` y un
manifiesto JSON lateral. El manifiesto registra la región, el tamaño, SHA-256,
conteos por tabla y el total de filas; no contiene valores de los registros.
Los archivos se excluyen de Git. Trátalos como información sensible, limita
su acceso y guárdalos fuera del repositorio para su conservación.

Se puede elegir otra carpeta local:

```powershell
py -3.13 scripts/postgres/operations.py backup --region ags --output-dir D:\Respaldos\UniSelecciones
```

## 3. Restaurar y comprobar sin tocar desarrollo

Valida el respaldo con:

```powershell
py -3.13 scripts/postgres/operations.py verify --archive backups/postgres/uniselecciones-ags-<fecha>.dump
```

El comando valida el SHA-256 y el tamaño, crea un PostgreSQL temporal con
almacenamiento desechable, sin volumen persistente, sin puerto publicado y con
`--network none`, restaura el dump y compara el conteo de cada tabla contra el
manifiesto. El contenedor se elimina al terminar. No se conecta a los nodos de
desarrollo ni modifica sus bases.

Para una recuperación operativa, primero valida el archivo con `verify`.
Después provisiona una instancia y un volumen **nuevos y aislados** para la
región afectada, prepara sus extensiones y crea una base vacía con la versión
compatible de PostgreSQL. Restaura allí con `pg_restore --no-owner
--no-privileges --exit-on-error --dbname <base_nueva> <archivo.dump>`. Ejecuta
conteos y consultas funcionales antes de dirigir tráfico a esa instancia.
Conserva el nodo original detenido o aislado hasta que la revisión de la
recuperación termine; no restaures sobre la base activa.

## Alcance y límites

- El respaldo es lógico y regional; no combina fragmentos de otras regiones.
- No incluye roles globales, configuración del servidor, certificados TLS,
  llaves, volúmenes Docker ni archivos `.env`. Resguarda y provisiona esos
  elementos por separado.
- No es recuperación a un instante en el tiempo (PITR). Para ello se requiere
  archivar y retener WAL, además de probar ese procedimiento.
- La comparación de conteos confirma cantidad por tabla, no igualdad de cada
  valor. Conserva SHA-256 para detectar alteración del archivo.
- `verify` demuestra que el dump se puede restaurar y que los conteos coinciden
  en un contenedor desechable; no demuestra una conmutación regional ni la
  disponibilidad de VPN.
- El almacenamiento temporal de `verify` está limitado a 1 GiB; una base mayor
  requiere ampliar ese límite antes de comprobar su restauración.
- Repite las verificaciones después de cambios de esquema y registra fecha,
  región, resultado, tamaño, conteos agregados y limitaciones en
  `docs/evidencias/issue-40.md`. No incluyas credenciales, datos personales ni
  el archivo de respaldo en la evidencia.
