-- Migración aditiva para exigir el cambio de contraseña al primer acceso.
-- Aplicar una vez en cada nodo PostgreSQL.
ALTER TABLE uniselecciones.usuario
    ADD COLUMN IF NOT EXISTS requiere_cambio_clave boolean NOT NULL DEFAULT false;
