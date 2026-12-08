package com.glea.weather.acquisition;

import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.Optional;
import java.util.UUID;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
public class AcquisitionRunRepository {
    private final JdbcClient jdbcClient;

    public AcquisitionRunRepository(JdbcClient jdbcClient) {
        this.jdbcClient = jdbcClient;
    }

    public int save(AcquisitionRun run) {
        if (run == null) {
            throw new IllegalArgumentException("Acquisition run must not be null.");
        }
        return jdbcClient.sql("""
                INSERT INTO public.acquisition_runs
                    (run_id, station_id, requested_start, requested_end, requested_at)
                VALUES (:runId, :stationId, :requestedStart, :requestedEnd, :requestedAt)
                """)
                .param("runId", run.runId())
                .param("stationId", run.stationId())
                .param("requestedStart", run.requestedStart())
                .param("requestedEnd", run.requestedEnd())
                // El controlador JDBC de PostgreSQL admite OffsetDateTime para TIMESTAMPTZ, pero no Instant.
                .param("requestedAt", run.requestedAt().atOffset(ZoneOffset.UTC))
                .update();
    }

    /**
     * Registra el resultado y la hora de finalización solo si aún no hay resultado.
     *
     * @throws IllegalArgumentException si falta un argumento o el instante tiene precisión inferior al microsegundo
     * @throws IllegalStateException    si no se actualiza exactamente una fila
     */
    public void markResult(UUID runId, String result, Instant completedAt) {
        requireRunId(runId);
        if (result == null || completedAt == null) {
            throw new IllegalArgumentException("Result and completion time are required.");
        }
        OffsetDateTime completedAtUtc = toUtc(completedAt);
        int rows = jdbcClient.sql("""
                UPDATE public.acquisition_runs
                SET result = :result, completed_at = :completedAt
                WHERE run_id = :runId AND result IS NULL
                """)
                .param("result", result)
                .param("completedAt", completedAtUtc)
                .param("runId", runId)
                .update();
        if (rows != 1) {
            throw new IllegalStateException("Expected to update exactly one acquisition run result.");
        }
    }

    /**
     * Registra la persistencia completada o fallida sin sobrescribir una carga completada.
     *
     * @param persistedAtOrNull hora de persistencia, o {@code null} si ha fallado
     * @throws IllegalArgumentException si falta el identificador, el estado no es válido
     *                                  o el instante tiene precisión inferior al microsegundo
     * @throws IllegalStateException    si no se actualiza exactamente una fila
     */
    public void markPersistence(UUID runId, String status, Instant persistedAtOrNull) {
        requireRunId(runId);
        String condition = switch (status) {
            case "complete" -> "result = 'complete' AND persistence_status IN ('pending','failed')";
            case "failed" -> "persistence_status <> 'complete'";
            case null, default -> throw new IllegalArgumentException("Persistence status must be complete or failed.");
        };
        OffsetDateTime persistedAtUtc = persistedAtOrNull == null ? null : toUtc(persistedAtOrNull);
        int rows = jdbcClient.sql("""
                UPDATE public.acquisition_runs
                SET persistence_status = :status, persisted_at = :persistedAt
                WHERE run_id = :runId AND %s
                """.formatted(condition))
                .param("status", status)
                .param("persistedAt", persistedAtUtc)
                .param("runId", runId)
                .update();
        if (rows != 1) {
            throw new IllegalStateException("Expected to update exactly one acquisition run persistence status.");
        }
    }

    /**
     * Consulta el resultado y el estado de persistencia de una ejecución.
     *
     * @return estado de la ejecución, o vacío si no existe
     * @throws IllegalArgumentException si falta el identificador
     */
    public Optional<RunState> findState(UUID runId) {
        requireRunId(runId);
        return jdbcClient.sql("""
                SELECT result, persistence_status
                FROM public.acquisition_runs
                WHERE run_id = :runId
                """)
                .param("runId", runId)
                .query((row, number) -> new RunState(row.getString("result"), row.getString("persistence_status")))
                .optional();
    }

    private static void requireRunId(UUID runId) {
        if (runId == null) {
            throw new IllegalArgumentException("Run ID must not be null.");
        }
    }

    private static OffsetDateTime toUtc(Instant instant) {
        if (instant.getNano() % 1_000 != 0) {
            throw new IllegalArgumentException("Timestamp must use PostgreSQL microsecond precision.");
        }
        return instant.atOffset(ZoneOffset.UTC);
    }
}
