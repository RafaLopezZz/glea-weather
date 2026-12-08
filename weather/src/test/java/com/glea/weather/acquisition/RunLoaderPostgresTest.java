package com.glea.weather.acquisition;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;
import java.util.UUID;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.transaction.support.TransactionTemplate;

import com.glea.weather.aemet.AemetPayload;
import com.glea.weather.raw.RawFileStore;
import com.glea.weather.raw.StoredRawFile;
import com.glea.weather.station.StationRepository;

@EnabledIfSystemProperty(named = "acquisition.runs.postgres.test", matches = "true")
class RunLoaderPostgresTest {

    private static final DateChunk CHUNK = new DateChunk(LocalDate.of(2025, 1, 1), LocalDate.of(2025, 1, 2));
    private static final Instant REQUESTED_AT = Instant.parse("2025-02-01T10:00:00Z");
    private static final Instant COMPLETED_AT = REQUESTED_AT.plusSeconds(1);
    private static final Instant NOW = COMPLETED_AT.plusSeconds(1).plusNanos(123_456_789);

    @TempDir
    Path root;

    @Test
    void alteredOriginalLeavesNoRowsAndMarksPersistenceFailed() throws IOException {
        withRun("complete", run -> {
            StoredRawFile stored = run.store("[{}]", StandardCharsets.US_ASCII, null);
            Files.writeString(root.resolve(stored.relativePath()), "[[]]");

            assertThrows(IllegalStateException.class, () -> run.loader.load(run.id));

            assertEquals(new RunState("complete", "failed"), run.state());
            run.assertRows(0, 0);
        });
    }

    @Test
    void recoversFailedPersistenceUsingTheSameRun() throws IOException {
        withRun("complete", run -> {
            run.repository.markPersistence(run.id, "failed", null);
            run.store("""
                    [{"nombre":"Ñ"}]
                    """, StandardCharsets.UTF_8, "application/json; CHARSET=\"UTF-8\"");

            run.loader.load(run.id);

            assertEquals(new RunState("complete", "complete"), run.state());
            run.assertRows(1, 1);
            assertEquals(List.of(new WeatherRow(0, null, "Ñ", null)), run.records());
            OffsetDateTime persistedAt = run.jdbc.sql("""
                    SELECT persisted_at FROM public.acquisition_runs WHERE run_id = :id
                    """).param("id", run.id).query(OffsetDateTime.class).single();
            assertEquals(Instant.parse("2025-02-01T10:00:02.123456Z"), persistedAt.toInstant());
        });
    }

    @Test
    void rejectsSecondLoadWithoutAddingRows() throws IOException {
        withRun("complete", run -> {
            run.store("[{}]", StandardCharsets.US_ASCII, null);
            run.loader.load(run.id);

            var error = assertThrows(IllegalStateException.class, () -> run.loader.load(run.id));

            assertEquals("Run already persisted", error.getMessage());
            assertEquals(new RunState("complete", "complete"), run.state());
            run.assertRows(1, 1);
        });
    }

    @Test
    void rejectsFailedDownloadWithoutChangingItsState() throws IOException {
        withRun("failed", run -> {
            var error = assertThrows(IllegalStateException.class, () -> run.loader.load(run.id));

            assertTrue(error.getMessage().contains("download again with a new run"));
            assertEquals(new RunState("failed", "pending"), run.state());
            run.assertRows(0, 0);
        });
    }

    @Test
    void preservesLatin9TextDecimalCommaDateAndPosition() throws IOException {
        withRun("complete", run -> {
            run.store("""
                    [{"fecha":"2025-01-01","nombre":"Ñ€","valor":"12,3"},{"nombre":"Otro"}]
                    """, Charset.forName("ISO-8859-15"), "application/json");

            run.loader.load(run.id);

            assertEquals(List.of(new WeatherRow(0, CHUNK.start(), "Ñ€", "12,3"),
                    new WeatherRow(1, null, "Otro", null)), run.records());
            assertEquals("string", run.jdbc.sql("""
                    SELECT jsonb_typeof(w.payload->'valor')
                    FROM public.weather_records w JOIN public.raw_files f ON f.id = w.raw_file_id
                    WHERE f.run_id = :id AND w.position = 0
                    """).param("id", run.id).query(String.class).single());
        });
    }

    @Test
    void rollsBackAllRowsWhenPostgresRejectsTheSecondRecord() throws IOException {
        withRun("complete", run -> {
            // JSON admite el escape NUL, pero PostgreSQL no lo admite en JSONB.
            run.store("[{}, {\"nombre\":\"secret-body-marker\\u0000\"}]", StandardCharsets.US_ASCII, null);

            var error = assertThrows(IllegalStateException.class, () -> run.loader.load(run.id));

            assertEquals("Could not insert weather record.", error.getMessage());
            assertNull(error.getCause());
            assertEquals(new RunState("complete", "failed"), run.state());
            run.assertRows(0, 0);
        });
    }

    private void withRun(String result, RunCheck check) throws IOException {
        String url = requiredEnvironment("GLEAWEATHER_TEST_JDBC_URL");
        assertTrue(url.startsWith("jdbc:postgresql://") && url.endsWith("/gleaweather_test"),
                "Use an explicit PostgreSQL URL ending in /gleaweather_test without URL parameters");
        var dataSource = new DriverManagerDataSource(url, requiredEnvironment("GLEAWEATHER_TEST_DB_USER"),
                requiredEnvironment("GLEAWEATHER_TEST_DB_PASSWORD"));
        JdbcClient jdbc = JdbcClient.create(dataSource);
        assertEquals("gleaweather_test", jdbc.sql("SELECT current_database()").query(String.class).single());
        var transaction = new TransactionTemplate(new DataSourceTransactionManager(dataSource));
        var repository = new AcquisitionRunRepository(jdbc);
        var manifestWriter = new ManifestWriter(root);
        var rawFileStore = new RawFileStore(root);
        var loader = new RunLoader(repository, manifestWriter, rawFileStore, jdbc, transaction,
                Clock.fixed(NOW, ZoneOffset.UTC));
        UUID id = UUID.randomUUID();
        long stationId = new StationRepository(jdbc).save("LOADER_TEST_" + System.nanoTime(), "RUN-STATION", null);
        try {
            assertEquals(1, repository.save(new AcquisitionRun(id, stationId, CHUNK.start(), CHUNK.end(),
                    REQUESTED_AT)));
            repository.markResult(id, result, COMPLETED_AT);
            check.run(new TestRun(id, jdbc, repository, loader, rawFileStore, manifestWriter));
        } finally {
            jdbc.sql("""
                    DELETE FROM public.weather_records
                    WHERE raw_file_id IN (SELECT id FROM public.raw_files WHERE run_id = :id)
                    """).param("id", id).update();
            jdbc.sql("DELETE FROM public.raw_files WHERE run_id = :id").param("id", id).update();
            jdbc.sql("DELETE FROM public.acquisition_runs WHERE run_id = :id").param("id", id).update();
            jdbc.sql("DELETE FROM public.stations WHERE id = :id").param("id", stationId).update();
        }
    }

    private static String requiredEnvironment(String name) {
        String value = System.getenv(name);
        assertNotNull(value, "Set " + name + " explicitly before enabling the PostgreSQL test");
        return value;
    }

    @FunctionalInterface
    private interface RunCheck {
        void run(TestRun run) throws IOException;
    }

    private record WeatherRow(int position, LocalDate date, String name, String value) {
    }

    private record TestRun(UUID id, JdbcClient jdbc, AcquisitionRunRepository repository, RunLoader loader,
            RawFileStore rawFileStore, ManifestWriter manifestWriter) {

        StoredRawFile store(String json, Charset charset, String contentType) {
            var payload = new AemetPayload(json.getBytes(charset), contentType);
            StoredRawFile stored = rawFileStore.store("7211B", id, CHUNK, payload);
            manifestWriter.write(new AcquisitionManifest(AcquisitionManifest.CONTRACT_ID, id, "7211B",
                    CHUNK.start(), CHUNK.end(), REQUESTED_AT, COMPLETED_AT, "complete", null, "AEMET",
                    1, 1, List.of(ManifestFile.of(stored, CHUNK, contentType))));
            return stored;
        }

        RunState state() {
            return repository.findState(id).orElseThrow();
        }

        void assertRows(long rawFiles, long records) {
            assertEquals(rawFiles, jdbc.sql("SELECT count(*) FROM public.raw_files WHERE run_id = :id")
                    .param("id", id).query(Long.class).single());
            assertEquals(records, jdbc.sql("""
                    SELECT count(*) FROM public.weather_records w JOIN public.raw_files f ON f.id = w.raw_file_id
                    WHERE f.run_id = :id
                    """).param("id", id).query(Long.class).single());
        }

        List<WeatherRow> records() {
            return jdbc.sql("""
                    SELECT w.position, w.record_date, w.payload->>'nombre' AS nombre, w.payload->>'valor' AS valor
                    FROM public.weather_records w JOIN public.raw_files f ON f.id = w.raw_file_id
                    WHERE f.run_id = :id ORDER BY w.position
                    """).param("id", id).query((row, number) -> new WeatherRow(row.getInt("position"),
                            row.getObject("record_date", LocalDate.class), row.getString("nombre"),
                            row.getString("valor"))).list();
        }
    }
}
