package com.glea.weather.acquisition;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;

/**
 * Divide el periodo solicitado [inicio, fin) en tramos consecutivos que AEMET acepta.
 * Cada tramo empieza justo donde termina el anterior, sin solaparse ni dejar huecos.
 * No accede a la red ni a la base de datos.
 */
public final class ChunkPlanner {

    /** Duración del tramo que usa el cliente de referencia climaemet para una estación. */
    static final int MAX_MONTHS = 5;

    private ChunkPlanner() {
    }

    public static List<DateChunk> plan(LocalDate start, LocalDate end) {
        return plan(start, end, MAX_MONTHS);
    }

    static List<DateChunk> plan(LocalDate start, LocalDate end, int maxMonths) {
        if (start == null || end == null) {
            throw new IllegalArgumentException("Period bounds are required.");
        }
        if (!start.isBefore(end)) {
            throw new IllegalArgumentException("Period start must be before the exclusive end.");
        }
        if (maxMonths < 1) {
            throw new IllegalArgumentException("Chunk length must be at least one month.");
        }

        List<DateChunk> chunks = new ArrayList<>();
        LocalDate chunkStart = start;
        while (chunkStart.isBefore(end)) {
            LocalDate candidateEnd = chunkStart.plusMonths(maxMonths);
            LocalDate chunkEnd = candidateEnd.isBefore(end) ? candidateEnd : end;
            chunks.add(new DateChunk(chunkStart, chunkEnd));
            chunkStart = chunkEnd;
        }
        return List.copyOf(chunks);
    }
}
