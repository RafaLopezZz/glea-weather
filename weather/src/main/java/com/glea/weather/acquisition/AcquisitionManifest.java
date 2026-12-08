package com.glea.weather.acquisition;

import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.UUID;

/**
 * Albarán de una ejecución de adquisición: qué se pidió, qué ficheros llegaron y cómo terminó.
 * Se escribe también cuando la descarga falla (decisión B del 19-11-2026).
 */
public record AcquisitionManifest(
        String contractId,
        UUID runId,
        String stationId,
        LocalDate requestedStart,
        LocalDate requestedEnd,
        Instant requestedAt,
        Instant completedAt,
        String result,
        String error,
        String source,
        int chunksPlanned,
        int chunksObtained,
        List<ManifestFile> files) {

    public static final String CONTRACT_ID = "glea-weather.acquisition-manifest/v1";

    public AcquisitionManifest {
        if (!CONTRACT_ID.equals(contractId)) {
            throw new IllegalArgumentException("Versión de manifiesto no soportada: " + contractId);
        }
        if (runId == null || requestedStart == null || requestedEnd == null
                || requestedAt == null || completedAt == null || result == null || files == null) {
            throw new IllegalArgumentException("Faltan campos obligatorios del manifiesto.");
        }
        if (stationId == null || stationId.isBlank()) {
            throw new IllegalArgumentException("La estación es obligatoria.");
        }
        if (source == null || source.isBlank()) {
            throw new IllegalArgumentException("El origen es obligatorio.");
        }

        files = List.copyOf(files);

        if (!requestedStart.isBefore(requestedEnd)) {
            throw new IllegalArgumentException("requestedStart debe ser anterior a requestedEnd.");
        }
        if (completedAt.isBefore(requestedAt)) {
            throw new IllegalArgumentException("completedAt no puede ser anterior a requestedAt.");
        }
        if (chunksPlanned < 1) {
            throw new IllegalArgumentException("Debe haber al menos un tramo previsto.");
        }
        if (chunksObtained != files.size()) {
            throw new IllegalArgumentException("chunksObtained debe coincidir con el número de ficheros.");
        }
        if (chunksObtained > chunksPlanned) {
            throw new IllegalArgumentException("chunksObtained no puede superar a chunksPlanned.");
        }

        switch (result) {
            case "complete" -> {
                if (error != null) {
                    throw new IllegalArgumentException("error debe ser nulo cuando result es complete.");
                }
                if (chunksObtained != chunksPlanned) {
                    throw new IllegalArgumentException(
                            "Un manifiesto complete debe tener todos los tramos previstos.");
                }
            }
            case "failed" -> {
                if (error == null || error.isBlank()) {
                    throw new IllegalArgumentException("Un manifiesto failed necesita un mensaje de error.");
                }
            }
            default -> throw new IllegalArgumentException("result solo puede ser 'complete' o 'failed'.");
        }
    }
}
