package com.glea.weather.acquisition;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.ArrayList;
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
import com.glea.weather.station.StationRepository;

@EnabledIfSystemProperty(named = "acquisition.runs.postgres.test", matches = "true")
class AcquisitionServicePostgresTest {

    private static final String STATION = "7211B";
    private static final LocalDate START = LocalDate.of(2025, 1, 1);
    private static final LocalDate END = LocalDate.of(2025, 12, 1);
    private static final String HTTP_429 = "AEMET daily data HTTP request failed. Status: 429";
    private static final Clock CLOCK = Clock.fixed(Instant.parse("2025-12-02T10:00:00.123456789Z"),
            ZoneOffset.UTC);

    @TempDir
    Path root;

    @Test
    void completesAndLoadsThreeChunks() throws IOException {
        withStation(fixture -> {
            UUID id = fixture.service((station, chunk) -> payload(chunk)).download(START, END);

            assertEquals(id, fixture.runId());
            AcquisitionManifest manifest = fixture.writer().read(STATION, id);
            assertEquals("complete", manifest.result());
            assertNull(manifest.error());
            assertEquals(3, manifest.chunksPlanned());
            assertEquals(3, manifest.chunksObtained());
            assertEquals(3, manifest.files().size());
            assertEquals(new RunState("complete", "complete"), fixture.repository().findState(id).orElseThrow());
            assertEquals(3, fixture.rawFileCount(id));
            assertEquals(List.of(START, LocalDate.of(2025, 6, 1), LocalDate.of(2025, 11, 1)),
                    fixture.recordDates(id));
        });
    }

    @Test
    void failsOnSecondChunkWithoutLoadingAnyFiles() throws IOException {
        withStation(fixture -> {
            var failure = new IllegalStateException(HTTP_429);
            List<LocalDate> fetched = new ArrayList<>();
            var service = fixture.service((station, chunk) -> {
                fetched.add(chunk.start());
                if (fetched.size() == 2) {
                    throw failure;
                }
                return payload(chunk);
            });

            assertSame(failure, assertThrows(IllegalStateException.class, () -> service.download(START, END)));

            assertEquals(List.of(START, LocalDate.of(2025, 6, 1)), fetched);
            UUID id = fixture.runId();
            AcquisitionManifest manifest = fixture.writer().read(STATION, id);
            assertEquals("failed", manifest.result());
            assertEquals(HTTP_429, manifest.error());
            assertEquals(3, manifest.chunksPlanned());
            assertEquals(1, manifest.chunksObtained());
            assertEquals(1, manifest.files().size());
            assertTrue(Files.isRegularFile(root.resolve(manifest.files().getFirst().relativePath())));
            assertEquals(new RunState("failed", "pending"), fixture.repository().findState(id).orElseThrow());
            assertEquals(0, fixture.rawFileCount(id));
            assertTrue(fixture.recordDates(id).isEmpty());
        });
    }

    @Test
    void leavesResultNullWhenChunkAndManifestWriteFail() throws IOException {
        withStation(fixture -> {
            var failure = new IllegalStateException(HTTP_429);
            var manifestFailure = new IllegalStateException("Manifest write failed.");
            var writer = mock(ManifestWriter.class);
            when(writer.write(any(AcquisitionManifest.class))).thenThrow(manifestFailure);
            var service = new AcquisitionService(() -> fixture.stationId(), (station, chunk) -> {
                throw failure;
            }, fixture.repository(), fixture.rawStore(), writer, fixture.loader(), CLOCK);

            var error = assertThrows(IllegalStateException.class, () -> service.download(START, END));

            assertSame(failure, error);
            assertArrayEquals(new Throwable[] { manifestFailure }, error.getSuppressed());
            assertNull(fixture.repository().findState(fixture.runId()).orElseThrow().result());
        });
    }

    @Test
    void overflowingPeriodLeavesNoRunOrFilesAndCallsNoAemetDependency() throws IOException {
        withStation(fixture -> {
            var inventory = mock(AcquisitionService.StationInventory.class);
            var fetcher = mock(AcquisitionService.DailyFetcher.class);
            var service = fixture.service(inventory, fetcher);

            assertThrows(IllegalArgumentException.class,
                    () -> service.download(LocalDate.MAX.minusDays(1), LocalDate.MAX));

            verifyNoInteractions(inventory, fetcher);
            assertTrue(fixture.jdbc().sql("SELECT run_id FROM public.acquisition_runs WHERE station_id = :stationId")
                    .param("stationId", fixture.stationId()).query(UUID.class).list().isEmpty());
            try (var files = Files.list(root)) {
                assertEquals(0, files.count());
            }
        });
    }

    private static AemetPayload payload(DateChunk chunk) {
        String json = "[{\"fecha\":\"" + chunk.start() + "\"}]";
        return new AemetPayload(json.getBytes(StandardCharsets.US_ASCII), "application/json");
    }

    private void withStation(StationCheck check) throws IOException {
        String url = requiredEnvironment("GLEAWEATHER_TEST_JDBC_URL");
        assertTrue(url.startsWith("jdbc:postgresql://") && url.endsWith("/gleaweather_test"),
                "Use an explicit PostgreSQL URL ending in /gleaweather_test without URL parameters");
        var dataSource = new DriverManagerDataSource(url, requiredEnvironment("GLEAWEATHER_TEST_DB_USER"),
                requiredEnvironment("GLEAWEATHER_TEST_DB_PASSWORD"));
        JdbcClient jdbc = JdbcClient.create(dataSource);
        assertEquals("gleaweather_test", jdbc.sql("SELECT current_database()").query(String.class).single());
        var transaction = new TransactionTemplate(new DataSourceTransactionManager(dataSource));
        var repository = new AcquisitionRunRepository(jdbc);
        var writer = new ManifestWriter(root);
        var rawStore = new RawFileStore(root);
        var loader = new RunLoader(repository, writer, rawStore, jdbc, transaction, CLOCK);
        long stationId = new StationRepository(jdbc).save("DOWNLOAD_TEST_" + System.nanoTime(), "RUN-STATION", null);
        try {
            check.run(new TestStation(stationId, jdbc, repository, writer, rawStore, loader));
        } finally {
            jdbc.sql("""
                    DELETE FROM public.weather_records WHERE raw_file_id IN (
                        SELECT f.id FROM public.raw_files f JOIN public.acquisition_runs r ON r.run_id = f.run_id
                        WHERE r.station_id = :stationId)
                    """).param("stationId", stationId).update();
            jdbc.sql("""
                    DELETE FROM public.raw_files WHERE run_id IN (
                        SELECT run_id FROM public.acquisition_runs WHERE station_id = :stationId)
                    """).param("stationId", stationId).update();
            jdbc.sql("DELETE FROM public.acquisition_runs WHERE station_id = :stationId")
                    .param("stationId", stationId).update();
            jdbc.sql("DELETE FROM public.stations WHERE id = :stationId").param("stationId", stationId).update();
        }
    }

    private static String requiredEnvironment(String name) {
        String value = System.getenv(name);
        assertNotNull(value, "Set " + name + " explicitly before enabling the PostgreSQL test");
        return value;
    }

    @FunctionalInterface
    private interface StationCheck {
        void run(TestStation station) throws IOException;
    }

    private record TestStation(long stationId, JdbcClient jdbc, AcquisitionRunRepository repository,
            ManifestWriter writer, RawFileStore rawStore, RunLoader loader) {

        AcquisitionService service(AcquisitionService.DailyFetcher fetcher) {
            return service(() -> stationId, fetcher);
        }

        AcquisitionService service(AcquisitionService.StationInventory inventory, AcquisitionService.DailyFetcher fetcher) {
            return new AcquisitionService(inventory, fetcher, repository, rawStore, writer, loader, CLOCK);
        }

        UUID runId() {
            return jdbc.sql("SELECT run_id FROM public.acquisition_runs WHERE station_id = :stationId")
                    .param("stationId", stationId).query(UUID.class).single();
        }

        long rawFileCount(UUID id) {
            return jdbc.sql("SELECT count(*) FROM public.raw_files WHERE run_id = :id")
                    .param("id", id).query(Long.class).single();
        }

        List<LocalDate> recordDates(UUID id) {
            return jdbc.sql("""
                    SELECT w.record_date FROM public.weather_records w
                    JOIN public.raw_files f ON f.id = w.raw_file_id
                    WHERE f.run_id = :id ORDER BY f.chunk_start, w.position
                    """).param("id", id).query(LocalDate.class).list();
        }
    }
}
