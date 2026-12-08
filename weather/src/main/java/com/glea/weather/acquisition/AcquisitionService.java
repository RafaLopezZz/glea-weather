package com.glea.weather.acquisition;

import java.time.Clock;
import java.time.DateTimeException;
import java.time.Instant;
import java.time.LocalDate;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import com.glea.weather.aemet.AemetPayload;
import com.glea.weather.raw.RawFileStore;

/** Coordina la descarga de originales de AEMET y su carga tras completar la descarga. */
public final class AcquisitionService {

    private static final Logger LOGGER = LoggerFactory.getLogger(AcquisitionService.class);
    private static final String STATION_ID = "7211B";
    private static final String SOURCE = "AEMET";

    private final StationInventory inventory;
    private final DailyFetcher fetcher;
    private final AcquisitionRunRepository runRepository;
    private final RawFileStore rawFileStore;
    private final ManifestWriter manifestWriter;
    private final RunLoader runLoader;
    private final Clock clock;

    /**
     * Crea el servicio con sus dependencias de descarga, almacenamiento y carga.
     *
     * @throws IllegalArgumentException si falta alguna dependencia
     */
    public AcquisitionService(StationInventory inventory, DailyFetcher fetcher,
            AcquisitionRunRepository runRepository, RawFileStore rawFileStore,
            ManifestWriter manifestWriter, RunLoader runLoader, Clock clock) {
        if (inventory == null || fetcher == null || runRepository == null || rawFileStore == null
                || manifestWriter == null || runLoader == null || clock == null) {
            throw new IllegalArgumentException("Acquisition service dependencies are required.");
        }
        this.inventory = inventory;
        this.fetcher = fetcher;
        this.runRepository = runRepository;
        this.rawFileStore = rawFileStore;
        this.manifestWriter = manifestWriter;
        this.runLoader = runLoader;
        this.clock = clock;
    }

    /**
     * Descarga y carga el periodo {@code [start, end)} para la estación 7211B.
     *
     * @return identificador de la ejecución descargada y cargada
     * @throws IllegalArgumentException si el periodo no se puede planificar
     */
    public UUID download(LocalDate start, LocalDate end) {
        List<DateChunk> chunks;
        try {
            chunks = ChunkPlanner.plan(start, end);
        } catch (DateTimeException failure) {
            throw new IllegalArgumentException("Could not plan the requested period.", failure);
        }

        long stationDbId = inventory.importStationInventory();
        UUID runId = UUID.randomUUID();
        Instant requestedAt = clock.instant().truncatedTo(ChronoUnit.MICROS);
        var run = new AcquisitionRun(runId, stationDbId, start, end, requestedAt);
        runRepository.save(run);

        List<ManifestFile> files = new ArrayList<>();
        int chunksPlanned = chunks.size();
        try {
            for (DateChunk chunk : chunks) {
                AemetPayload payload = fetcher.fetch(STATION_ID, chunk);
                var stored = rawFileStore.store(STATION_ID, runId, chunk, payload);
                files.add(ManifestFile.of(stored, chunk, payload.contentType()));
                LOGGER.info("tramo {}/{} {}–{} OK {} bytes", files.size(), chunksPlanned,
                        chunk.start(), chunk.end(), stored.byteSize());
            }
        } catch (RuntimeException failure) {
            recordFailure(run, chunksPlanned, files, failure);
            throw failure;
        }

        Instant completedAt = clock.instant().truncatedTo(ChronoUnit.MICROS);
        writeManifest(run, completedAt, "complete", null, chunksPlanned, files);
        runRepository.markResult(runId, "complete", completedAt);
        runLoader.load(runId);
        return runId;
    }

    /**
     * Registra el resultado en BD solo después de escribir el manifiesto.
     * Si falla el cierre, {@code result} queda a {@code NULL}: ejecución interrumpida sin cierre.
     */
    private void recordFailure(AcquisitionRun run, int chunksPlanned, List<ManifestFile> files,
            RuntimeException failure) {
        Instant completedAt = clock.instant().truncatedTo(ChronoUnit.MICROS);
        String error = failure.getMessage();
        if (error == null || error.isBlank()) {
            error = failure.getClass().getSimpleName();
        }
        try {
            writeManifest(run, completedAt, "failed", error, chunksPlanned, files);
            runRepository.markResult(run.runId(), "failed", completedAt);
        } catch (RuntimeException recordingFailure) {
            if (recordingFailure != failure) {
                failure.addSuppressed(recordingFailure);
            }
        }
        LOGGER.error("run_id={} error={}", run.runId(), error);
    }

    private void writeManifest(AcquisitionRun run, Instant completedAt, String result, String error,
            int chunksPlanned, List<ManifestFile> files) {
        manifestWriter.write(new AcquisitionManifest(AcquisitionManifest.CONTRACT_ID, run.runId(), STATION_ID,
                run.requestedStart(), run.requestedEnd(), run.requestedAt(), completedAt, result, error,
                SOURCE, chunksPlanned, files.size(), files));
    }

    /** Importa el inventario y devuelve el identificador de la estación en la base de datos. */
    @FunctionalInterface
    public interface StationInventory {
        long importStationInventory();
    }

    /** Descarga los datos diarios de una estación para un tramo. Los errores han de estar saneados. */
    @FunctionalInterface
    public interface DailyFetcher {
        AemetPayload fetch(String stationId, DateChunk chunk);
    }
}
