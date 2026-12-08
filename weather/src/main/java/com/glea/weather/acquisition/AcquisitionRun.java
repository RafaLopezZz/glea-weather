package com.glea.weather.acquisition;

import java.time.Instant;
import java.time.LocalDate;
import java.util.UUID;

/**
 * Solo metadatos de la petición: la fecha de fin es exclusiva y no implica cobertura.
 */
public record AcquisitionRun(UUID runId, Long stationId, LocalDate requestedStart,
        LocalDate requestedEnd, Instant requestedAt) {

    public AcquisitionRun {
        if (runId == null || stationId == null || requestedStart == null
                || requestedEnd == null || requestedAt == null) {
            throw new IllegalArgumentException("All acquisition run fields are required.");
        }
        if (!requestedStart.isBefore(requestedEnd)) {
            throw new IllegalArgumentException("Requested start must be before the exclusive end.");
        }
        // Rechaza la pérdida de precisión en lugar de redondear la marca temporal sin avisar.
        if (requestedAt.getNano() % 1_000 != 0) {
            throw new IllegalArgumentException("Requested at must use PostgreSQL microsecond precision.");
        }
    }
}
