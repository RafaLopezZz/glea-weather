package com.glea.weather.acquisition;

import java.time.LocalDate;

/**
 * Tramo de una petición según la convención del proyecto [inicio, fin): inicio
 * incluido y fin excluido.
 * AEMET espera un fin inclusivo; la conversión a su formato se hace solo aquí.
 */
public record DateChunk(LocalDate start, LocalDate end) {

    public DateChunk {
        if (start == null || end == null) {
            throw new IllegalArgumentException("Chunk bounds are required.");
        }
        if (!start.isBefore(end)) {
            throw new IllegalArgumentException("Chunk start must be before the exclusive end.");
        }
    }

    /** Primer instante solicitado a AEMET, por ejemplo, 2010-01-01T00:00:00UTC. */
    public String aemetStart() {
        return start + "T00:00:00UTC";
    }

    /**
     * Último instante solicitado a AEMET (inclusive): el día anterior a {@code end}
     * a las 23:59:59.
     */
    public String aemetEnd() {
        return end.minusDays(1) + "T23:59:59UTC";
    }
}
