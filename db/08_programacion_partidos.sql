\set ON_ERROR_STOP on

\if :{?id_inicio}
\else
\set id_inicio 1000000
\endif
SELECT (:id_inicio)::bigint + 999999 AS id_fin \gset

BEGIN;

SET search_path TO uniselecciones, public;

-- El anfitrión puede registrar un rival externo sin crearle una selección local.
ALTER TABLE partido
    ALTER COLUMN id_sel_visita DROP NOT NULL;

ALTER TABLE partido
    ADD COLUMN IF NOT EXISTS nombre_rival varchar(120);

ALTER TABLE partido
    DROP CONSTRAINT IF EXISTS ck_partido_selecciones_distintas;
ALTER TABLE partido
    ADD CONSTRAINT ck_partido_selecciones_distintas
    CHECK (id_sel_visita IS NULL OR id_sel_local <> id_sel_visita);

ALTER TABLE partido
    DROP CONSTRAINT IF EXISTS ck_partido_nombre_rival;
ALTER TABLE partido
    ADD CONSTRAINT ck_partido_nombre_rival
    CHECK (nombre_rival IS NULL OR btrim(nombre_rival) <> '');

-- La sede y el torneo se crean al programar el partido, sin añadir tablas.
CREATE SEQUENCE IF NOT EXISTS seq_sede AS bigint
    START WITH :id_inicio MINVALUE :id_inicio MAXVALUE :id_fin;
CREATE SEQUENCE IF NOT EXISTS seq_torneo AS bigint
    START WITH :id_inicio MINVALUE :id_inicio MAXVALUE :id_fin;
ALTER SEQUENCE seq_sede MINVALUE :id_inicio MAXVALUE :id_fin;
ALTER SEQUENCE seq_torneo MINVALUE :id_inicio MAXVALUE :id_fin;

ALTER TABLE sede
    ALTER COLUMN id_sede SET DEFAULT nextval('seq_sede');
ALTER TABLE torneo
    ALTER COLUMN id_torneo SET DEFAULT nextval('seq_torneo');
ALTER SEQUENCE seq_sede OWNED BY sede.id_sede;
ALTER SEQUENCE seq_torneo OWNED BY torneo.id_torneo;

SELECT setval(
    'seq_sede',
    GREATEST(:id_inicio, COALESCE(MAX(id_sede), :id_inicio)),
    COALESCE(MAX(id_sede) >= :id_inicio, false)
) FROM sede;
SELECT setval(
    'seq_torneo',
    GREATEST(:id_inicio, COALESCE(MAX(id_torneo), :id_inicio)),
    COALESCE(MAX(id_torneo) >= :id_inicio, false)
) FROM torneo;

GRANT USAGE, SELECT ON SEQUENCE seq_sede, seq_torneo TO u_api;
GRANT ALL PRIVILEGES ON SEQUENCE seq_sede, seq_torneo TO uni_admin;

DROP INDEX IF EXISTS uq_partido_pareja_fecha;
CREATE UNIQUE INDEX uq_partido_pareja_fecha
    ON partido (
        LEAST(id_sel_local, COALESCE(id_sel_visita, 0)),
        GREATEST(id_sel_local, COALESCE(id_sel_visita, 0)),
        (fecha_hora::date)
    );

COMMENT ON COLUMN partido.id_sel_visita IS
    'Selección visitante opcional; puede ser externa o un rival capturado como texto.';
COMMENT ON COLUMN partido.nombre_rival IS
    'Nombre del rival capturado por la institución cuando no tiene una selección registrada.';

COMMIT;
