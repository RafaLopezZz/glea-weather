package com.glea.weather.acquisition;

import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.Charset;
import java.sql.Types;
import java.time.Clock;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.UUID;

import org.springframework.dao.DataAccessException;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.transaction.support.TransactionTemplate;

import com.glea.weather.raw.RawFileStore;
import com.glea.weather.raw.StoredRawFile;

import tools.jackson.core.JacksonException;
import tools.jackson.databind.DeserializationFeature;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Carga o recupera una descarga completa sin modificar sus originales. */
public class RunLoader {

    private static final String STATION_ID = "7211B";
    private static final Charset DEFAULT_CHARSET = Charset.forName("ISO-8859-15");
    private static final JsonMapper JSON = JsonMapper.builder()
            .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
            .enable(DeserializationFeature.USE_BIG_DECIMAL_FOR_FLOATS)
            .build();

    private final AcquisitionRunRepository runRepository;
    private final ManifestWriter manifestWriter;
    private final RawFileStore rawFileStore;
    private final JdbcClient jdbc;
    private final TransactionTemplate transaction;
    private final Clock clock;

    /**
     * Crea el cargador con acceso al almacén de originales y a la transacción de escritura.
     *
     * @throws IllegalArgumentException si falta alguna dependencia
     */
    public RunLoader(AcquisitionRunRepository runRepository, ManifestWriter manifestWriter, RawFileStore rawFileStore,
            JdbcClient jdbc, TransactionTemplate transaction, Clock clock) {
        if (runRepository == null || manifestWriter == null || rawFileStore == null
                || jdbc == null || transaction == null || clock == null) {
            throw new IllegalArgumentException("Run loader dependencies are required.");
        }
        this.runRepository = runRepository;
        this.manifestWriter = manifestWriter;
        this.rawFileStore = rawFileStore;
        this.jdbc = jdbc;
        this.transaction = transaction;
        this.clock = clock;
    }

    /**
     * Verifica y carga todos los ficheros del manifiesto en una sola transacción.
     * Se decodifica una copia con el charset declarado; si falta el parámetro o el
     * Content-Type, se usa ISO-8859-15.
     */
    public void load(UUID runId) {
        RunState state = runRepository.findState(runId)
                .orElseThrow(() -> new IllegalStateException("Acquisition run not found."));
        if ("complete".equals(state.persistenceStatus())) {
            throw new IllegalStateException("Run already persisted");
        }
        if (!"complete".equals(state.result())) {
            throw new IllegalStateException("Incomplete download; download again with a new run.");
        }
        if (!"pending".equals(state.persistenceStatus()) && !"failed".equals(state.persistenceStatus())) {
            throw new IllegalStateException("Run persistence status is not pending or failed.");
        }

        try {
            AcquisitionManifest manifest = manifestWriter.read(STATION_ID, runId);
            if (!runId.equals(manifest.runId()) || !state.result().equals(manifest.result())) {
                throw new IllegalStateException("Manifest does not match the acquisition run state.");
            }
            List<ParsedFile> files = manifest.files().stream().map(this::readFile).toList();
            transaction.executeWithoutResult(status -> {
                for (ParsedFile file : files) {
                    long rawFileId = insertRawFile(runId, file.manifest());
                    int position = 0;
                    for (JsonNode record : file.records()) {
                        insertRecord(rawFileId, position++, record);
                    }
                }
                runRepository.markPersistence(runId, "complete", clock.instant().truncatedTo(ChronoUnit.MICROS));
            });
        } catch (RuntimeException failure) {
            try {
                runRepository.markPersistence(runId, "failed", null);
            } catch (RuntimeException updateFailure) {
                if (updateFailure != failure) {
                    failure.addSuppressed(updateFailure);
                }
            }
            throw failure;
        }
    }

    private ParsedFile readFile(ManifestFile file) {
        byte[] bytes = rawFileStore.readVerified(new StoredRawFile(file.relativePath(), file.byteSize(), file.sha256()));
        Charset charset = contentCharset(file.contentType());
        JsonNode array;
        try {
            String decoded = charset.newDecoder().decode(ByteBuffer.wrap(bytes)).toString();
            array = JSON.readTree(decoded);
        } catch (CharacterCodingException | JacksonException exception) {
            // Jackson puede incluir fragmentos del original en sus mensajes.
            throw new IllegalStateException("Could not decode or parse RAW file.");
        }
        if (!array.isArray()) {
            throw new IllegalStateException("RAW file must contain a JSON array of objects.");
        }
        for (JsonNode record : array) {
            if (!record.isObject()) {
                throw new IllegalStateException("RAW file must contain a JSON array of objects.");
            }
        }
        return new ParsedFile(file, array);
    }

    private static Charset contentCharset(String contentType) {
        if (contentType == null) {
            return DEFAULT_CHARSET;
        }
        try {
            Charset declared = MediaType.parseMediaType(contentType).getCharset();
            return declared == null ? DEFAULT_CHARSET : declared;
        } catch (IllegalArgumentException exception) {
            throw new IllegalStateException("Invalid RAW file Content-Type.");
        }
    }

    private long insertRawFile(UUID runId, ManifestFile file) {
        return jdbc.sql("""
                INSERT INTO public.raw_files (run_id, relative_path, chunk_start, chunk_end, byte_size, sha256)
                VALUES (:runId, :relativePath, :chunkStart, :chunkEnd, :byteSize, :sha256)
                RETURNING id
                """)
                .param("runId", runId)
                .param("relativePath", file.relativePath())
                .param("chunkStart", file.chunkStart())
                .param("chunkEnd", file.chunkEnd())
                .param("byteSize", file.byteSize())
                .param("sha256", file.sha256())
                .query(Long.class).single();
    }

    private void insertRecord(long rawFileId, int position, JsonNode record) {
        LocalDate date = recordDate(record.get("fecha"));
        try {
            jdbc.sql("""
                    INSERT INTO public.weather_records (raw_file_id, position, record_date, payload)
                    VALUES (:rawFileId, :position, :recordDate, CAST(:payload AS jsonb))
                    """)
                    .param("rawFileId", rawFileId)
                    .param("position", position)
                    .param("recordDate", date, Types.DATE)
                    .param("payload", JSON.writeValueAsString(record))
                    .update();
        } catch (DataAccessException | JacksonException exception) {
            // Un error de JSONB puede incluir parte del payload en el detalle de PostgreSQL.
            throw new IllegalStateException("Could not insert weather record.");
        }
    }

    private static LocalDate recordDate(JsonNode fecha) {
        if (fecha == null) {
            return null;
        }
        if (!fecha.isString()) {
            throw new IllegalStateException("Invalid weather record date.");
        }
        try {
            return LocalDate.parse(fecha.stringValue());
        } catch (DateTimeParseException exception) {
            throw new IllegalStateException("Invalid weather record date.");
        }
    }

    private record ParsedFile(ManifestFile manifest, JsonNode records) {
    }
}
