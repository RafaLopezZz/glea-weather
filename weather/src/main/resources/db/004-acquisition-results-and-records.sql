-- 004: resultado de la adquisición, ficheros originales y registros meteorológicos técnicos.
-- Alcance: G2 acotado (decisión del 15-11-2026). Aplicar una sola vez a gleaweather_test
-- después de 001-003. No se eliminan filas en cascada, así se conservan las evidencias.
BEGIN;

-- 1. Los resultados de la adquisición y de la persistencia en PostgreSQL se guardan por separado.
ALTER TABLE public.acquisition_runs
    ADD COLUMN result VARCHAR(10),
    ADD COLUMN completed_at TIMESTAMPTZ,
    ADD COLUMN persistence_status VARCHAR(10) NOT NULL DEFAULT 'pending',
    ADD COLUMN persisted_at TIMESTAMPTZ,

    -- 'partial' queda fuera del alcance del G2 acotado.
    ADD CONSTRAINT chk_acquisition_result
        CHECK (result IN ('complete', 'failed')),
    ADD CONSTRAINT chk_acquisition_persistence_status
        CHECK (persistence_status IN ('pending', 'complete', 'failed')),

    -- Solo hay un resultado si se ha registrado su hora de finalización, y viceversa.
    ADD CONSTRAINT chk_acquisition_result_completed_at
        CHECK ((result IS NULL) = (completed_at IS NULL)),
    -- persisted_at solo tiene valor cuando se ha confirmado la persistencia.
    ADD CONSTRAINT chk_acquisition_persisted_at
        CHECK ((persistence_status = 'complete') = (persisted_at IS NOT NULL)),
    -- Solo se pueden persistir los registros de una descarga completa.
    ADD CONSTRAINT chk_acquisition_persist_only_complete
        CHECK (persistence_status <> 'complete' OR result = 'complete'),
    -- Las marcas temporales no pueden ser anteriores a la petición.
    ADD CONSTRAINT chk_acquisition_completed_after_request
        CHECK (completed_at IS NULL OR completed_at >= requested_at),
    ADD CONSTRAINT chk_acquisition_persisted_after_completion
        CHECK (persisted_at IS NULL OR persisted_at >= completed_at);

-- 2. Una fila por fichero original guardado en disco (uno por cada tramo solicitado).
CREATE TABLE public.raw_files (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES public.acquisition_runs(run_id),
    relative_path TEXT NOT NULL,
    chunk_start DATE NOT NULL,
    chunk_end DATE NOT NULL,
    byte_size BIGINT NOT NULL,
    sha256 CHAR(64) NOT NULL,

    CONSTRAINT uq_raw_files_run_path UNIQUE (run_id, relative_path),
    CONSTRAINT uq_raw_files_run_chunk UNIQUE (run_id, chunk_start),
    -- Los tramos usan la misma convención [inicio, fin) que la petición.
    CONSTRAINT chk_raw_files_chunk CHECK (chunk_start < chunk_end),
    CONSTRAINT chk_raw_files_size CHECK (byte_size > 0),
    -- SHA-256 en hexadecimal con minúsculas.
    CONSTRAINT chk_raw_files_sha256 CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    -- Ruta relativa a la raíz de RAW, sin rutas absolutas, letras de unidad ni "..".
    CONSTRAINT chk_raw_files_relative_path CHECK (
        relative_path <> ''
        AND relative_path !~ '^[/\\]'
        AND relative_path !~ '^[A-Za-z]:'
        AND relative_path !~ '(^|[/\\])\.\.([/\\]|$)'
    )
);

-- 3. Una fila por cada elemento del array JSON de AEMET, en su posición original.
-- payload es una copia técnica que se puede consultar; el fichero RAW sigue siendo el original.
-- Las fechas repetidas y los valores especiales (p. ej., "Acum") se conservan tal como llegan.
CREATE TABLE public.weather_records (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    raw_file_id BIGINT NOT NULL REFERENCES public.raw_files(id),
    position INTEGER NOT NULL,
    record_date DATE,
    payload JSONB NOT NULL,

    CONSTRAINT uq_weather_records_file_position UNIQUE (raw_file_id, position),
    CONSTRAINT chk_weather_records_position CHECK (position >= 0),
    CONSTRAINT chk_weather_records_payload CHECK (jsonb_typeof(payload) = 'object')
);

COMMIT;
