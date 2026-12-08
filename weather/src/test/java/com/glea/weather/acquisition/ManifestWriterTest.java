package com.glea.weather.acquisition;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.UUID;
import java.util.stream.Stream;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

class ManifestWriterTest {

    private static final UUID RUN_ID = UUID.fromString("00000000-0000-0000-0000-000000000123");
    private static final String STATION_ID = "7211B";
    private static final String SOURCE = "AEMET OpenData: valores/climatologicos/diarios";
    private static final String CONTENT_TYPE = "text/plain;charset=ISO-8859-15";
    private static final String HASH = "a".repeat(64);
    private static final LocalDate START = LocalDate.of(2026, 1, 1);
    private static final LocalDate END = LocalDate.of(2026, 1, 31);
    private static final Instant REQUESTED_AT = Instant.parse("2026-02-01T10:00:00Z");
    private static final Instant COMPLETED_AT = Instant.parse("2026-02-01T10:05:00Z");

    @TempDir
    Path root;

    private static AcquisitionManifest sampleManifest() {
        ManifestFile file1 = new ManifestFile("7211B/" + RUN_ID + "/2026-01-01_2026-01-16.json",
                START, LocalDate.of(2026, 1, 16), 1024L, HASH, CONTENT_TYPE);
        ManifestFile file2 = new ManifestFile("7211B/" + RUN_ID + "/2026-01-16_2026-01-31.json",
                LocalDate.of(2026, 1, 16), END, 2048L, HASH, CONTENT_TYPE);
        return new AcquisitionManifest(AcquisitionManifest.CONTRACT_ID, RUN_ID, STATION_ID, START, END,
                REQUESTED_AT, COMPLETED_AT, "complete", null, SOURCE, 2, 2, List.of(file1, file2));
    }

    @Test
    void writesManifestAndReturnsRelativePath() throws IOException {
        ManifestWriter writer = new ManifestWriter(root);
        AcquisitionManifest original = sampleManifest();

        String relativePath = writer.write(original);

        String expectedRelative = "7211B/00000000-0000-0000-0000-000000000123/manifest.json";
        assertEquals(expectedRelative, relativePath);

        Path manifestPath = root.resolve(expectedRelative);
        assertTrue(Files.exists(manifestPath));

        AcquisitionManifest readBack = writer.read(STATION_ID, RUN_ID);
        assertEquals(original, readBack);
    }

    @Test
    void writesContractFieldsAndIsoDateToJson() throws IOException {
        JsonNode json = writeAndReadJson();

        assertEquals("glea-weather.acquisition-manifest/v1", json.path("contract_id").stringValue(null), "contract_id");
        assertEquals(2, json.path("chunks_planned").intValue(-1), "chunks_planned");
        assertEquals(2, json.path("chunks_obtained").intValue(-1), "chunks_obtained");
        JsonNode requestedStart = json.path("requested_start");
        assertTrue(requestedStart.isString(), "requested_start must be an ISO date string");
        assertEquals("2026-01-01", requestedStart.stringValue());
        assertEquals(HASH, json.at("/files/0/sha256").stringValue(null), "files[0].sha256");
    }

    @Test
    void omitsApiKeyFromJson() throws IOException {
        assertNull(writeAndReadJson().findValue("api_key"));
    }

    @Test
    void writesAndReadsFailedManifestWithoutDownloadedFiles() {
        ManifestWriter writer = new ManifestWriter(root);
        AcquisitionManifest failed = new AcquisitionManifest(AcquisitionManifest.CONTRACT_ID, RUN_ID, STATION_ID,
                START, END, REQUESTED_AT, COMPLETED_AT, "failed", "Download timed out", SOURCE, 2, 0, List.of());

        writer.write(failed);

        assertEquals(failed, writer.read(STATION_ID, RUN_ID));
    }

    private JsonNode writeAndReadJson() throws IOException {
        String relativePath = new ManifestWriter(root).write(sampleManifest());
        return JsonMapper.builder().build().readTree(Files.readString(root.resolve(relativePath)));
    }

    @Test
    void readWithStringRunIdOverload() {
        ManifestWriter writer = new ManifestWriter(root);
        AcquisitionManifest original = sampleManifest();
        writer.write(original);

        AcquisitionManifest readBack = writer.read(STATION_ID, RUN_ID.toString());
        assertEquals(original, readBack);
    }

    @Test
    void readRejectsManifestFromAnotherRun() throws IOException {
        ManifestWriter writer = new ManifestWriter(root);
        UUID otherRunId = UUID.fromString("00000000-0000-0000-0000-000000000456");
        copyManifestTo(writer, STATION_ID, otherRunId);

        assertThrows(IllegalStateException.class, () -> writer.read(STATION_ID, otherRunId));
    }

    @Test
    void readRejectsManifestFromAnotherStation() throws IOException {
        ManifestWriter writer = new ManifestWriter(root);
        String otherStationId = "9999X";
        copyManifestTo(writer, otherStationId, RUN_ID);

        assertThrows(IllegalStateException.class, () -> writer.read(otherStationId, RUN_ID));
    }

    private void copyManifestTo(ManifestWriter writer, String stationId, UUID runId) throws IOException {
        Path original = root.resolve(writer.write(sampleManifest()));
        Path target = root.resolve(ManifestWriter.relativePath(stationId, runId));
        Files.createDirectories(target.getParent());
        Files.copy(original, target);
    }

    @Test
    void neverOverwritesExistingManifest() {
        ManifestWriter writer = new ManifestWriter(root);
        AcquisitionManifest original = sampleManifest();
        writer.write(original);

        IllegalStateException error = assertThrows(IllegalStateException.class, () -> writer.write(original));
        assertTrue(error.getMessage().contains("already exists"));
    }

    @Test
    void leavesNoTemporaryFilesBehind() throws IOException {
        ManifestWriter writer = new ManifestWriter(root);
        AcquisitionManifest original = sampleManifest();
        String relativePath = writer.write(original);

        Path parent = root.resolve(relativePath).getParent();
        try (Stream<Path> files = Files.list(parent)) {
            assertEquals(1, files.count());
        }
    }

    @Test
    void relativePathMatchesConventions() {
        String path = ManifestWriter.relativePath(STATION_ID, RUN_ID);

        assertEquals("7211B/00000000-0000-0000-0000-000000000123/manifest.json", path);
        assertFalse(path.startsWith("/"));
        assertFalse(path.contains("\\"));
        assertFalse(path.contains(".."));
    }

    @Test
    void rejectsInvalidStationOrRunId() {
        assertThrows(IllegalArgumentException.class, () -> ManifestWriter.relativePath(null, RUN_ID));
        assertThrows(IllegalArgumentException.class, () -> ManifestWriter.relativePath("..", RUN_ID));
        assertThrows(IllegalArgumentException.class, () -> ManifestWriter.relativePath("a/b", RUN_ID));
        assertThrows(IllegalArgumentException.class, () -> ManifestWriter.relativePath(STATION_ID, null));
    }

    @Test
    void readThrowsUncheckedIOExceptionWhenFileNotFound() {
        ManifestWriter writer = new ManifestWriter(root);
        assertThrows(UncheckedIOException.class, () -> writer.read(STATION_ID, RUN_ID));
    }

    @Test
    void readThrowsIllegalStateExceptionWhenJsonIsCorrupt() throws IOException {
        ManifestWriter writer = new ManifestWriter(root);
        String relative = ManifestWriter.relativePath(STATION_ID, RUN_ID);
        Path target = root.resolve(relative);
        Files.createDirectories(target.getParent());
        Files.writeString(target, "{ corrupt json ...", StandardCharsets.UTF_8);

        assertThrows(IllegalStateException.class, () -> writer.read(STATION_ID, RUN_ID));
    }

    @Test
    void readRejectsJsonNull() throws IOException {
        ManifestWriter writer = new ManifestWriter(root);
        Path target = root.resolve(ManifestWriter.relativePath(STATION_ID, RUN_ID));
        Files.createDirectories(target.getParent());
        Files.writeString(target, "null");

        assertThrows(IllegalStateException.class, () -> writer.read(STATION_ID, RUN_ID));
    }

    @Test
    void writeRejectsNullManifest() {
        ManifestWriter writer = new ManifestWriter(root);
        assertThrows(IllegalArgumentException.class, () -> writer.write(null));
    }

    @Test
    void constructorRejectsNull() {
        assertThrows(IllegalArgumentException.class, () -> new ManifestWriter(null));
        assertThrows(IllegalArgumentException.class, () -> new ManifestWriter(root, null));
    }
}
