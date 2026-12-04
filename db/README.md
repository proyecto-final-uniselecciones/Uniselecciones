# Base de datos relacional

Esta carpeta contiene una adaptación de **12 tablas relacionales** para el
alcance actual de UniSelecciones. Conserva las funciones del producto:
universidades, sedes, torneos, cuentas y roles, selecciones, jugadores,
entrenamientos, check-in, rutinas, lesiones, partidos y estadísticas.

## Las 12 tablas

1. `universidad`
2. `sede`
3. `torneo`
4. `usuario`
5. `seleccion`
6. `jugador`
7. `entrenamiento`
8. `checkin`
9. `rutina`
10. `lesion`
11. `partido`
12. `estadistica`

## Adaptaciones para mantener el límite de 12

La propuesta inicial modela 13 tablas y la segunda entrega amplía el esquema a
17. Esta versión mantiene las entidades funcionales y aplica estas
reducciones:

- El catálogo `deporte` se omite porque el alcance actual es solo baloncesto.
- No se crea un catálogo independiente `tipo_lesion`, ya que no tiene atributos
  dependientes propios en esta versión. El tipo de lesión se recibe como texto,
  se cifra mediante `fn_cifrar()` y se almacena en `lesion.tipo` como `bytea`.
- `directorio_fragmentos` se deriva de `universidad.region` y de la
  configuración de nodos del despliegue.
- Los fragmentos deportivos y privados de `jugador` se unifican en una tabla.
  Matrícula, fecha de nacimiento, teléfono, contacto de emergencia, tipo de
  sangre y alergias se guardan como columnas `bytea` cifradas. La matrícula
  además tiene un HMAC para detectar duplicados. `v_plantilla` y las vistas de
  analítica no exponen esos campos.
- `BITACORA_CAMBIOS` no entra en el límite de 12. La auditoría debe implementarse
  en el componente de seguridad/eventos; no está incluida todavía en estos
  scripts. Si la rúbrica exige que sea una tabla PostgreSQL, habrá que ampliar
  el modelo a 13 tablas o acordar cuál entidad sustituir.

El registro estadístico permanece en PostgreSQL porque se usa para cerrar
partidos y consultar rendimiento por jugador. La unicidad de las métricas usa
la llave compuesta `(id_partido, id_jugador, metrica)`. No se declara FK local
para el jugador en `estadistica`: el jugador visitante puede vivir en otro
nodo.

## Normalización

- **1FN:** cada columna contiene un solo valor relacional. Los datos privados
  cifrados están en columnas `bytea` individuales, no en arreglos ni objetos
  JSON.
- **2FN:** las tablas con llave compuesta (`checkin` y `estadistica`) guardan
  atributos que dependen de la llave completa.
- **3FN:** universidades, sedes, selecciones, torneos, usuarios y jugadores
  tienen identidad propia. Los datos que dependen de otra entidad se referencian
  con FK; no se repite la universidad en cada fila hija. La pertenencia local se
  obtiene desde la selección y se valida con triggers para jugadores,
  entrenamientos y partidos. Las regiones, roles, estados y métricas usan tipos
  de dominio enumerados.

`partido.id_sel_visita` y `estadistica.id_jugador` no tienen FK local porque
pueden apuntar a datos de otro nodo. La API valida esas referencias consultando
el nodo propietario. El esquema valida el formato básico de correo; el alta
debe aplicar el patrón institucional configurado para cada universidad. Para
UAA, el patrón de estudiante es `^al[0-9]{6}@edu\.uaa\.mx$`.

La matrícula se guarda cifrada y su HMAC incluye el identificador de universidad
para que dos instituciones puedan usar matrículas coincidentes sin colisión.
La analítica usa seudónimos HMAC, no hashes simples de IDs predecibles; configura
`app.seudonimo_key` en la conexión que consulta las vistas de analítica.

## Cifrado de datos médicos

Los datos relacionados con lesiones se protegen mediante las funciones
criptográficas de PostgreSQL proporcionadas por `pgcrypto`.

La tabla `lesion` almacena los siguientes campos:

| Campo | Tipo | Protección |
|---|---|---|
| `tipo` | `bytea NOT NULL` | Cifrado simétrico mediante `fn_cifrar()` |
| `observacion_cif` | `bytea` | Cifrado simétrico mediante `fn_cifrar()` |

El tipo de lesión se recibe como texto desde la API, pero se cifra antes de
almacenarse. La columna `lesion.tipo` no guarda el texto original en claro.

La función `fn_cifrar(text)` utiliza la clave configurada mediante
`app.cripto_key` y devuelve el contenido cifrado como `bytea`. La función
`fn_descifrar(bytea)` recupera el texto original cuando la conexión dispone de
la misma clave.

El procedimiento `sp_registrar_lesion` también cifra el tipo y la observación
antes de insertarlos. Las rutas de FastAPI que registran y consultan lesiones
utilizan `fn_cifrar()` y `fn_descifrar()` respectivamente, conservando el
formato de texto que consume el frontend.

Las consultas de lesiones mantienen los filtros de autorización por entrenador,
selección y jugador. El descifrado se realiza al construir las respuestas de
las rutas autorizadas.

La API configura `app.cripto_key` por transacción mediante `connect_db()`. La
clave se obtiene de `APP_CRIPTO_KEY` en el archivo `.env` local, que no debe
incorporarse al repositorio ni compartirse.

## Catálogo para el registro

`06_catalogo_universidades.sql` carga 16 instituciones afiliadas a ANUIES:
7 de Aguascalientes, 7 de Jalisco y 2 de Zacatecas. Los IDs de los catálogos
deben ser idénticos en todos los nodos. Es una lista inicial verificable, no
el padrón completo de instituciones con RVOE; la institución puede agregar
otras al catálogo si hace falta.

## Rangos de identificadores por nodo

`01_esquema.sql` acepta `id_inicio` de `psql` y limita las secuencias locales
al bloque de un millón de IDs que inicia ahí. Usa `1000000` para AGS,
`2000000` para JAL y `3000000` para ZAC. Si no se pasa el parámetro, se usa
AGS. El catálogo replicado `universidad` recibe IDs explícitos e idénticos en
los tres nodos. Las sedes y torneos de calendario creados por la institución
son locales al nodo propietario y usan IDs de su bloque regional.

## Fragmentación y directorio

La fragmentación horizontal primaria usa `universidad.region` como función de
asignación para `id_univ`. El mismo directorio se consulta en cada nodo con:

```sql
SELECT * FROM v_directorio_fragmentos ORDER BY region, id_univ;
```

| Región | Nodo lógico | Puerto local (`.env`) | IDs locales |
|---|---|---|---:|
| AGS | `pg_ags` | `PG_AGS_PORT` (5432 por defecto) | 1000000–1999999 |
| JAL | `pg_jalisco` | `PG_JALISCO_PORT` (5433 por defecto) | 2000000–2999999 |
| ZAC | `pg_zacatecas` | `PG_ZACATECAS_PORT` (5434 por defecto) | 3000000–3999999 |

La vista deriva una fila por universidad del catálogo replicado y asigna su nodo
primario por región. Los nombres de servicio y puertos son los valores locales
de Docker Compose; en equipos remotos el host se resuelve con la configuración
de red/VPN del despliegue.

Los registros operativos se asignan así: `usuario` y `seleccion` por su
`id_univ`; `jugador` y `entrenamiento` por la universidad de su selección;
`checkin` por el entrenamiento (el trigger exige que el jugador pertenezca a
esa selección); `rutina` y `lesion` por el jugador; `partido` por la selección
local y su sede; y `estadistica` por el partido. Por eso las estadísticas de
un jugador visitante se almacenan junto al partido local. Los triggers
rechazan usuarios y selecciones de otra región y las relaciones derivadas
validan localidad. Las sedes se asignan según `id_univ`; los torneos creados
para calendarios institucionales permanecen junto con los partidos del nodo.

| Fragmento lógico | Asignación primaria |
|---|---|
| `USU_x`, `SEL_x` | `id_univ` de la región `x` |
| `JUG_DEP_x` (`v_jugador_deportivo`), `JUG_PRIV_x` (`v_jugador_privado`) | `id_univ` de la selección del jugador |
| `ENTR_x` | Universidad de la selección del entrenamiento |
| `CHK_x` | Universidad del entrenamiento; jugador de la misma selección |
| `RUT_x`, `LES_x` | Universidad de la selección del jugador |
| `PAR_x` | Universidad de la selección local |
| `EST_x` | Universidad del partido al que pertenecen las estadísticas |
| `UNIV` | Catálogo replicado; no es un fragmento primario |
| `SEDE` | Universidad propietaria (`id_univ`) |
| `TORNEO` | Nodo de los partidos asociados; los catálogos globales cargados se replican |

En estos nombres, `x` es `AGS`, `JAL` o `ZAC`. Los fragmentos derivados usan
las relaciones descritas arriba para resolver la región aunque su tabla no
almacene directamente `id_univ`.

Para cada relación operativa `T`, su fragmento primario regional `T_x` contiene
las filas cuyo propietario está asignado a `x` (`AGS`, `JAL` o `ZAC`). La
completitud y disjunción horizontal quedan expresadas como:

```text
T = T_AGS UNION ALL T_JAL UNION ALL T_ZAC
T_x INTERSECT T_y = ∅, para x ≠ y
```

Las tres regiones cubren todo el dominio de `region_universitaria`, así que la
unión reconstruye `T` sin duplicar filas operativas. Los catálogos replicados
se toman una sola vez al reconstruir el conjunto global; sus copias no se
consideran fragmentos primarios.

La fragmentación vertical lógica de `jugador` se expone como dos vistas,
`v_jugador_deportivo` y `v_jugador_privado`. Comparten únicamente la llave
primaria `id_jugador`; sus demás columnas son disjuntas. Un `JOIN` por esa llave
reconstruye la fila completa sin pérdida. Las vistas no agregan tablas ni
duplican almacenamiento, así que el modelo conserva las 12 tablas acordadas.
`v_plantilla` y `v_jugador_seudonimo` se derivan de la proyección deportiva.

## Aplicar los scripts

Desde la raíz del repositorio, en PowerShell:

```powershell
psql -h localhost -p 5432 -U uniselecciones -d uniselecciones `
  -v id_inicio=1000000 -f db/01_esquema.sql
psql -h localhost -p 5432 -U uniselecciones -d uniselecciones `
  -f db/06_catalogo_universidades.sql
psql -h localhost -p 5432 -U uniselecciones -d uniselecciones `
  -f db/02_logica.sql
psql -h localhost -p 5432 -U uniselecciones -d uniselecciones `
  -f db/03_roles.sql
```

Para los otros nodos, cambia el puerto e `id_inicio` por `5433`/`2000000` y
`5434`/`3000000`. Antes de insertar usuarios o selecciones, cada sesión debe
fijar su región:

```sql
SET app.region_nodo = 'AGS';
```

La API debe fijar `app.region_nodo`, `app.cripto_key` y `app.matricula_key` en
cada conexión. La conexión de analítica también fija `app.seudonimo_key`. En
entornos con réplica síncrona, debe activar `app.enforce_cp`; el perfil local
sin réplica lo deja desactivado.

Después de cargar el esquema, la lógica y los roles, aplica las migraciones
`08_programacion_partidos.sql` y `09_calendario_local_visitante.sql` en cada nodo:

```powershell
psql -h localhost -p 5432 -U uniselecciones -d uniselecciones -v id_inicio=1000000 -f db/08_programacion_partidos.sql
psql -h localhost -p 5432 -U uniselecciones -d uniselecciones -f db/09_calendario_local_visitante.sql
psql -h localhost -p 5433 -U uniselecciones -d uniselecciones -v id_inicio=2000000 -f db/08_programacion_partidos.sql
psql -h localhost -p 5433 -U uniselecciones -d uniselecciones -f db/09_calendario_local_visitante.sql
psql -h localhost -p 5434 -U uniselecciones -d uniselecciones -v id_inicio=3000000 -f db/08_programacion_partidos.sql
psql -h localhost -p 5434 -U uniselecciones -d uniselecciones -f db/09_calendario_local_visitante.sql
```

`03_roles.sql` crea roles de privilegios sin contraseña. Las cuentas de inicio
de sesión se crean en el despliegue con secretos externos y heredan esos roles.
El catálogo se basa en el [directorio de instituciones afiliadas de ANUIES](https://www.anuies.mx/instituciones-afiliadas/).

## Migraciones

### Contraseña temporal

La migración `07_clave_temporal.sql` agrega el indicador requerido para que las
cuentas creadas por una institución cambien su contraseña temporal al entrar.

Aplicarla una vez en cada nodo que ya tenga el esquema:

```powershell
psql -h localhost -p 5432 -U uniselecciones -d uniselecciones -f db/07_clave_temporal.sql
psql -h localhost -p 5433 -U uniselecciones -d uniselecciones -f db/07_clave_temporal.sql
psql -h localhost -p 5434 -U uniselecciones -d uniselecciones -f db/07_clave_temporal.sql
```

### Cifrado del tipo de lesión

En instalaciones nuevas, `01_esquema.sql` crea la columna `lesion.tipo` como
`bytea NOT NULL`.

En instalaciones existentes cuya columna todavía sea `varchar(100)`, se
proporciona el migrador:

`apps/api/scripts/migrate_injury_type.py`

El migrador realiza la conversión de los valores existentes mediante
`fn_cifrar()`, actualiza la restricción de contenido no vacío y comprueba que
los registros puedan descifrarse correctamente.

Está diseñado para ejecutarse en el nodo local AGS. Utiliza la cuenta
administrativa y las variables configuradas en `.env`, requiere conexión TLS
con `verify-full` y obtiene `APP_CRIPTO_KEY` sin mostrarla en pantalla.

Desde la raíz del repositorio, primero se puede verificar el estado de la
columna sin modificar la base de datos:

```bash
apps/api/.venv/bin/python apps/api/scripts/migrate_injury_type.py
```

Para aplicar la migración:

```bash
apps/api/.venv/bin/python apps/api/scripts/migrate_injury_type.py --apply
```

La migración se ejecuta dentro de una transacción. Si ocurre un error durante
la conversión o la verificación, los cambios se revierten.

El migrador actual está limitado al nodo AGS y no debe ejecutarse en JAL o ZAC
sin adaptar y verificar previamente su configuración.

### Programación institucional de partidos

`08_programacion_partidos.sql` habilita el registro de partidos por una cuenta
de institución. La selección se valida contra la universidad autenticada; el
entrenador y los jugadores consultan los partidos asociados con su selección.
La pantalla de calendario permite a una institución con varios equipos filtrar
por selección. La migración no agrega tablas al modelo de 12.

`09_calendario_local_visitante.sql` separa la selección propietaria del
calendario de los nombres mostrados en cancha y conserva el orden equipo local
(izquierda) y visitante (derecha). También asocia cada partido al calendario
de su selección y permite mostrar por separado partidos próximos y finalizados.
No agrega tablas al modelo de 12.

No se deben compartir las credenciales ni las llaves criptográficas del archivo
`.env`.

## Cuentas sintéticas de prueba

`04_datos_demo.sql` crea la universidad UAA con ID estable `1001` si aún no
existe y agrega tres usuarios ficticios con roles distintos para probar
permisos. Comparte la contraseña temporal `UniDemo#2026`; úsala solo en la base
local de desarrollo. No son cuentas reales y el inicio de sesión de Flutter
puede probarse contra FastAPI en el nodo local de Aguascalientes.

## Carga sintética de 100000 registros

`apps/api/scripts/generate_synthetic_data.py` crea entrenamientos sintéticos
reproducibles y los distribuye entre los tres nodos PostgreSQL. No usa nombres,
matrículas, correos ni información médica reales. Crea una cuenta de entrenador
y una selección por nodo solo si hacen falta; ambas quedan desactivadas y usan
un correo del dominio reservado `example.invalid`.

Primero configura `.env` a partir de `.env.example`, levanta los tres nodos y
aplica el esquema, la lógica y el catálogo de universidades en cada uno. Desde
PowerShell, usa el entorno virtual de la API:

```powershell
Set-Location apps/api
.\.venv\Scripts\Activate.ps1
python scripts/generate_synthetic_data.py --rows 100000 --seed 20261201
python scripts/generate_synthetic_data.py --rows 100000 --seed 20261201 --apply
```

El primer comando muestra el reparto sin conectarse. `--apply` reemplaza la
carga anterior marcada como `SINTETICO ISSUE9` en AGS, Jalisco y Zacatecas.
Puedes usar `--rows` para cargar más de cien mil registros; valores menores se
rechazan para conservar el criterio del issue. La semilla hace reproducibles
las fechas, tipos y duraciones.

Para retirar únicamente las filas de entrenamiento creadas por el script:

```powershell
python scripts/generate_synthetic_data.py --cleanup --apply
```

La limpieza conserva las cuentas, selecciones y sedes sintéticas desactivadas
para poder repetir la carga. No uses `--apply` contra una base de producción.
