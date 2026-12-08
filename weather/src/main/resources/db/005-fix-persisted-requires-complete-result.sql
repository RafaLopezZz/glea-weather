-- 005: corrige un caso no contemplado de NULL en 004.
-- En SQL, "result = 'complete'" devuelve NULL (no FALSE) cuando result es NULL,
-- y CHECK solo rechaza FALSE. Por eso 004 aceptaba persistence_status = 'complete'
-- en una ejecución sin resultado. IS NOT DISTINCT FROM trata NULL como un valor.
BEGIN;

ALTER TABLE public.acquisition_runs
    DROP CONSTRAINT chk_acquisition_persist_only_complete,
    ADD CONSTRAINT chk_acquisition_persist_only_complete
        CHECK (persistence_status <> 'complete' OR result IS NOT DISTINCT FROM 'complete');

COMMIT;
