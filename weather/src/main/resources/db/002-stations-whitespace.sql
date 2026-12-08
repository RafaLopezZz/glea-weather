BEGIN;

-- Caracteres que reconoce Character.isWhitespace(int) en Java 25 y que usan String.isBlank() y strip():
-- U+0009-000D, U+001C-0020, U+1680, U+2000-2006, U+2008-200A,
-- U+2028-2029, U+205F, U+3000. Se excluyen los espacios de no separación (00A0, 2007, 202F).
-- El conjunto explícito de BTRIM solo elimina estos caracteres de los extremos.
-- La comparación de igualdad los rechaza sin modificar el valor de entrada; también
-- se rechazan los valores vacíos o que solo contienen espacios en blanco.
-- Revisa este conjunto al actualizar las definiciones Unicode de Java.
-- VARCHAR(n) puede descartar espacios ASCII finales que superan la longitud antes
-- de evaluar CHECK, que ya no puede examinarlos. Aquí no se cambian los tipos de las columnas.
ALTER TABLE public.stations
    DROP CONSTRAINT chk_stations_provider,
    DROP CONSTRAINT chk_stations_indicativo,
    ADD CONSTRAINT chk_stations_provider
        CHECK (
            provider <> ''
            AND provider = BTRIM(provider,
                U&'\0009\000A\000B\000C\000D\001C\001D\001E\001F\0020\1680\2000\2001\2002\2003\2004\2005\2006\2008\2009\200A\2028\2029\205F\3000')
            AND provider = UPPER(provider)
        ),
    ADD CONSTRAINT chk_stations_indicativo
        CHECK (
            indicativo <> ''
            AND indicativo = BTRIM(indicativo,
                U&'\0009\000A\000B\000C\000D\001C\001D\001E\001F\0020\1680\2000\2001\2002\2003\2004\2005\2006\2008\2009\200A\2028\2029\205F\3000')
        );

-- ADD CHECK valida las filas existentes porque no se usa NOT VALID. Cualquier fallo
-- cancela la transacción y recupera las dos restricciones anteriores sin modificar las filas.
COMMIT;
