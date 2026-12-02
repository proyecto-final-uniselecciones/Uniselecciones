\set ON_ERROR_STOP on

BEGIN;

SET search_path TO uniselecciones, public;

ALTER TABLE partido
    ADD COLUMN IF NOT EXISTS id_seleccion_calendario bigint;
ALTER TABLE partido
    ADD COLUMN IF NOT EXISTS nombre_local varchar(120);
ALTER TABLE partido
    ADD COLUMN IF NOT EXISTS nombre_visitante varchar(120);

-- Las rutinas existentes siguen insertando partidos con su selección local.
-- Asigna esa selección al calendario antes de validar NOT NULL.
CREATE OR REPLACE FUNCTION tg_asignar_calendario_partido()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = uniselecciones, pg_catalog
AS $$
BEGIN
    IF NEW.id_seleccion_calendario IS NULL THEN
        NEW.id_seleccion_calendario := NEW.id_sel_local;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS tr_asignar_calendario_partido ON partido;
CREATE TRIGGER tr_asignar_calendario_partido
    BEFORE INSERT ON partido
    FOR EACH ROW
    EXECUTE FUNCTION tg_asignar_calendario_partido();

UPDATE partido
   SET id_seleccion_calendario = id_sel_local
 WHERE id_seleccion_calendario IS NULL;

ALTER TABLE partido
    ALTER COLUMN id_seleccion_calendario SET NOT NULL;

ALTER TABLE partido
    DROP CONSTRAINT IF EXISTS fk_partido_seleccion_calendario;
ALTER TABLE partido
    ADD CONSTRAINT fk_partido_seleccion_calendario
    FOREIGN KEY (id_seleccion_calendario)
    REFERENCES seleccion (id_seleccion);

ALTER TABLE partido
    DROP CONSTRAINT IF EXISTS ck_partido_nombre_local;
ALTER TABLE partido
    ADD CONSTRAINT ck_partido_nombre_local
    CHECK (nombre_local IS NULL OR btrim(nombre_local) <> '');

ALTER TABLE partido
    DROP CONSTRAINT IF EXISTS ck_partido_nombre_visitante;
ALTER TABLE partido
    ADD CONSTRAINT ck_partido_nombre_visitante
    CHECK (nombre_visitante IS NULL OR btrim(nombre_visitante) <> '');

CREATE INDEX IF NOT EXISTS ix_partido_calendario_fecha
    ON partido (id_seleccion_calendario, fecha_hora);

COMMENT ON COLUMN partido.id_seleccion_calendario IS
    'Selección cuyo calendario muestra este partido, independientemente de la localía.';
COMMENT ON COLUMN partido.nombre_local IS
    'Nombre capturado para el equipo 1, que juega como local.';
COMMENT ON COLUMN partido.nombre_visitante IS
    'Nombre capturado para el equipo 2, que juega como visitante.';

COMMIT;
