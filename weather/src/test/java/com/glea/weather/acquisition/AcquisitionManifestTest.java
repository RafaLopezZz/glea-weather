package com.glea.weather.acquisition;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.time.Instant;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

import org.junit.jupiter.api.Test;

import com.glea.weather.raw.StoredRawFile;

class AcquisitionManifestTest {

    private static final UUID RUN_ID = UUID.fromString("00000000-0000-0000-0000-000000000123");
    private static final String STATION_ID = "7211B";
    private static final String SOURCE = "AEMET OpenData: valores/climatologicos/diarios";
    private static final String CONTENT_TYPE = "text/plain;charset=ISO-8859-15";
    private static final String HASH = "a".repeat(64);
    private static final LocalDate START = LocalDate.of(2026, 1, 1);
    private static final LocalDate END = LocalDate.of(2026, 1, 31);
    private static final Instant REQUESTED_AT = Instant.parse("2026-02-01T10:00:00Z");
    private static final Instant COMPLETED_AT = Instant.parse("2026-02-01T10:05:00Z");

    private static ManifestFile sampleFile(int day) {
        LocalDate start = LocalDate.of(2026, 1, day);
        LocalDate end = start.plusDays(1);
        return new ManifestFile(STATION_ID + "/" + RUN_ID + "/" + start + "_" + end + ".json",
                start, end, 1024L, HASH, CONTENT_TYPE);
    }

    private static AcquisitionManifest manifest(String result, String error, int planned, int obtained,
            List<ManifestFile> files) {
        return new AcquisitionManifest(AcquisitionManifest.CONTRACT_ID, RUN_ID, STATION_ID, START, END,
                REQUESTED_AT, COMPLETED_AT, result, error, SOURCE, planned, obtained, files);
    }

    @Test
    void validCompleteManifestWithTwoOfTwoFiles() {
        AcquisitionManifest manifest = assertDoesNotThrow(
                () -> manifest("complete", null, 2, 2, List.of(sampleFile(1), sampleFile(2))));

        assertEquals("complete", manifest.result());
        assertNull(manifest.error());
        assertEquals(2, manifest.files().size());
    }

    @Test
    void completeWithErrorMessageIsRejected() {
        assertThrows(IllegalArgumentException.class,
                () -> manifest("complete", "Algo falló", 1, 1, List.of(sampleFile(1))));
    }

    @Test
    void completeWithFewerChunksObtainedThanPlannedIsRejected() {
        assertThrows(IllegalArgumentException.class,
                () -> manifest("complete", null, 2, 1, List.of(sampleFile(1))));
    }

    @Test
    void failedWithoutErrorOrWithBlankErrorIsRejected() {
        assertThrows(IllegalArgumentException.class, () -> manifest("failed", null, 2, 0, List.of()));
        assertThrows(IllegalArgumentException.class, () -> manifest("failed", "   ", 2, 0, List.of()));
    }

    @Test
    void failedWithOneOfThreeChunksAndErrorMessageIsValid() {
        AcquisitionManifest manifest = assertDoesNotThrow(
                () -> manifest("failed", "Timeout en el tramo 2", 3, 1, List.of(sampleFile(1))));

        assertEquals("failed", manifest.result());
        assertEquals(1, manifest.chunksObtained());
        assertEquals(3, manifest.chunksPlanned());
    }

    @Test
    void chunksObtainedDifferentFromFilesSizeIsRejected() {
        assertThrows(IllegalArgumentException.class,
                () -> manifest("complete", null, 2, 2, List.of(sampleFile(1))));
    }

    @Test
    void zeroChunksPlannedIsRejected() {
        assertThrows(IllegalArgumentException.class, () -> manifest("complete", null, 0, 0, List.of()));
    }

    @Test
    void resultPartialIsRejected() {
        assertThrows(IllegalArgumentException.class,
                () -> manifest("partial", null, 2, 1, List.of(sampleFile(1))));
    }

    @Test
    void unsupportedContractVersionIsRejected() {
        assertThrows(IllegalArgumentException.class, () -> new AcquisitionManifest(
                "glea-weather.acquisition-manifest/v2", RUN_ID, STATION_ID, START, END,
                REQUESTED_AT, COMPLETED_AT, "complete", null, SOURCE, 1, 1, List.of(sampleFile(1))));
    }

    @Test
    void completedAtBeforeRequestedAtIsRejected() {
        assertThrows(IllegalArgumentException.class, () -> new AcquisitionManifest(
                AcquisitionManifest.CONTRACT_ID, RUN_ID, STATION_ID, START, END,
                REQUESTED_AT, REQUESTED_AT.minusSeconds(1), "complete", null, SOURCE, 1, 1,
                List.of(sampleFile(1))));
    }

    @Test
    void emptyOrInvertedPeriodIsRejected() {
        List<ManifestFile> files = List.of(sampleFile(1));

        assertThrows(IllegalArgumentException.class, () -> new AcquisitionManifest(
                AcquisitionManifest.CONTRACT_ID, RUN_ID, STATION_ID, START, START,
                REQUESTED_AT, COMPLETED_AT, "complete", null, SOURCE, 1, 1, files));
        assertThrows(IllegalArgumentException.class, () -> new AcquisitionManifest(
                AcquisitionManifest.CONTRACT_ID, RUN_ID, STATION_ID, END, START,
                REQUESTED_AT, COMPLETED_AT, "complete", null, SOURCE, 1, 1, files));
    }

    @Test
    void filesListCannotBeModifiedFromOutside() {
        List<ManifestFile> mutableFiles = new ArrayList<>();
        mutableFiles.add(sampleFile(1));
        AcquisitionManifest manifest = manifest("complete", null, 1, 1, mutableFiles);

        mutableFiles.add(sampleFile(2));

        assertEquals(1, manifest.files().size());
        assertThrows(UnsupportedOperationException.class, () -> manifest.files().add(sampleFile(3)));
    }

    // ---------- ManifestFile ----------

    @Test
    void manifestFileOfCopiesEveryField() {
        StoredRawFile stored = new StoredRawFile("7211B/x/2026-01-01_2026-02-01.json", 12006, HASH);
        DateChunk chunk = new DateChunk(START, LocalDate.of(2026, 2, 1));

        ManifestFile file = ManifestFile.of(stored, chunk, CONTENT_TYPE);

        assertEquals(new ManifestFile("7211B/x/2026-01-01_2026-02-01.json", START,
                LocalDate.of(2026, 2, 1), 12006, HASH, CONTENT_TYPE), file);
    }

    @Test
    void manifestFileAcceptsUnknownContentType() {
        assertDoesNotThrow(() -> new ManifestFile("a.json", START, END, 1, HASH, null));
    }

    @Test
    void manifestFileFollowsTheRawFilesRules() {
        assertThrows(IllegalArgumentException.class, () -> new ManifestFile("a.json", START, END, 0, HASH, null));
        assertThrows(IllegalArgumentException.class,
                () -> new ManifestFile("a.json", START, END, 1, "sha256-hash-1", null));
        assertThrows(IllegalArgumentException.class,
                () -> new ManifestFile("a.json", START, END, 1, HASH.toUpperCase(), null));
        assertThrows(IllegalArgumentException.class, () -> new ManifestFile("a.json", END, START, 1, HASH, null));
        assertThrows(IllegalArgumentException.class, () -> new ManifestFile(" ", START, END, 1, HASH, null));
    }
}
