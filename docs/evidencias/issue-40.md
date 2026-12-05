# Evidencia del issue #40: monitoreo y recuperación PostgreSQL

**Fecha:** 2026-12-04 (hora local de Aguascalientes)

**Entorno:** Docker Desktop local, proyecto `proyecto-final-uniselecciones`
**Región respaldada:** AGS

## Comprobaciones ejecutadas

- `status --region all`: los primarios `pg_ags`, `pg_jalisco` y
  `pg_zacatecas` respondieron como disponibles. Los tres servicios standby no
  estaban en ejecución; el comando los señaló y terminó con estado de error,
  como corresponde cuando no se puede verificar la replicación.
- Para no cambiar ese entorno de desarrollo, se creó un proyecto Compose
  temporal con volúmenes y puertos propios, solo para AGS. `status --region
  ags` reportó el standby esperado en `streaming`, `sync`, con 0 bytes de
  rezago; `pg_is_in_recovery()` confirmó su rol de standby.
- Una fila sintética insertada en el primario temporal se leyó desde el standby.
  Se eliminó la tabla de prueba y después se retiraron los contenedores,
  volúmenes y red del proyecto temporal.
- `backup --region ags`: creó un dump lógico temporal y su manifiesto SHA-256.
  El respaldo registró 12 tablas y 33,410 filas.
- `verify --archive <dump>`: se restauró el dump en un contenedor PostgreSQL
  desechable, sin red, puertos publicados ni volumen persistente. La consulta
  de conteos devolvió las mismas 12 tablas y 33,410 filas; SHA-256, tamaño y
  conteos coincidieron con el manifiesto.
- El dump y su manifiesto se eliminaron después de verificar la restauración;
  no se guardaron datos de la base en el repositorio.

## Alcance pendiente de la evidencia

Esta ejecución confirma respaldo/restauración de la base local de AGS y
replicación `streaming/sync` en una instancia AGS recién creada y aislada. Los
standbys del proyecto de desarrollo permanecen apagados e intactos. No se
verificaron conectividad VPN entre equipos, conmutación a un standby ni
recuperación a un instante en el tiempo (PITR).
