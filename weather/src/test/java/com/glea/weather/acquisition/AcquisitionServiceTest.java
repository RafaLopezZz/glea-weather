package com.glea.weather.acquisition;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.verifyNoMoreInteractions;
import static org.mockito.Mockito.when;

import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.List;
import java.util.UUID;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.NullAndEmptySource;
import org.junit.jupiter.params.provider.ValueSource;
import org.mockito.ArgumentCaptor;

import com.glea.weather.aemet.AemetPayload;
import com.glea.weather.raw.RawFileStore;
import com.glea.weather.raw.StoredRawFile;

class AcquisitionServiceTest {

    private static final String STATION = "7211B";
    private static final LocalDate START = LocalDate.of(2025, 1, 1);
    private static final LocalDate END = LocalDate.of(2025, 9, 1);
    private static final DateChunk FIRST = new DateChunk(START, LocalDate.of(2025, 6, 1));
    private static final DateChunk SECOND = new DateChunk(FIRST.end(), END);
    private static final Instant REQUESTED = Instant.parse("2025-09-02T10:00:00.123456Z");
    private static final Instant COMPLETED = Instant.parse("2025-09-02T10:00:01.987654Z");
    private static final AemetPayload PAYLOAD = new AemetPayload(new byte[] { 1 }, "application/json");
    private static final StoredRawFile RAW_FIRST = new StoredRawFile("first.json", 1, "0".repeat(64));
    private static final StoredRawFile RAW_SECOND = new StoredRawFile("second.json", 1, "1".repeat(64));
    private static final long STATION_DB_ID = 42L;

    private final AcquisitionService.StationInventory inventory = mock(AcquisitionService.StationInventory.class);
    private final AcquisitionService.DailyFetcher fetcher = mock(AcquisitionService.DailyFetcher.class);
    private final AcquisitionRunRepository repository = mock(AcquisitionRunRepository.class);
    private final RawFileStore rawStore = mock(RawFileStore.class);
    private final ManifestWriter writer = mock(ManifestWriter.class);
    private final RunLoader loader = mock(RunLoader.class);
    private final Clock clock = mock(Clock.class);
    private final AcquisitionService service =
            new AcquisitionService(inventory, fetcher, repository, rawStore, writer, loader, clock);

    @Test
    void downloadsAndLoadsInOrderAfterSuccessfulPlanning() {
        stubFirstChunk();
        when(fetcher.fetch(STATION, SECOND)).thenReturn(PAYLOAD);
        when(rawStore.store(eq(STATION), any(UUID.class), eq(SECOND), eq(PAYLOAD))).thenReturn(RAW_SECOND);

        UUID id = service.download(START, END);

        var order = inOrder(inventory, repository, fetcher, rawStore, writer, loader);
        order.verify(inventory).importStationInventory();
        order.verify(repository).save(new AcquisitionRun(id, STATION_DB_ID, START, END, REQUESTED));
        order.verify(fetcher).fetch(STATION, FIRST);
        order.verify(rawStore).store(STATION, id, FIRST, PAYLOAD);
        order.verify(fetcher).fetch(STATION, SECOND);
        order.verify(rawStore).store(STATION, id, SECOND, PAYLOAD);
        order.verify(writer).write(manifest(id, "complete", null,
                List.of(ManifestFile.of(RAW_FIRST, FIRST, PAYLOAD.contentType()),
                        ManifestFile.of(RAW_SECOND, SECOND, PAYLOAD.contentType()))));
        order.verify(repository).markResult(id, "complete", COMPLETED);
        order.verify(loader).load(id);
        order.verifyNoMoreInteractions();
    }

    @ParameterizedTest
    @NullAndEmptySource
    @ValueSource(strings = { "  " })
    void usesExceptionClassForMissingErrorAndDoesNotLoad(String message) {
        stubFirstChunk();
        var original = new IllegalStateException(message);
        when(fetcher.fetch(STATION, SECOND)).thenThrow(original);

        assertSame(original, assertThrows(IllegalStateException.class, () -> service.download(START, END)));

        var saved = ArgumentCaptor.forClass(AcquisitionRun.class);
        var order = inOrder(repository, writer);
        order.verify(repository).save(saved.capture());
        UUID id = saved.getValue().runId();
        order.verify(writer).write(manifest(id, "failed", "IllegalStateException",
                List.of(ManifestFile.of(RAW_FIRST, FIRST, PAYLOAD.contentType()))));
        order.verify(repository).markResult(id, "failed", COMPLETED);
        verifyNoInteractions(loader);
    }

    @Test
    void suppressesManifestFailureWithoutMarkingResultAndRethrowsOriginal() {
        stubFirstChunk();
        var original = new IllegalStateException("Download failed.");
        var manifestFailure = new IllegalStateException("Manifest write failed.");
        when(fetcher.fetch(STATION, SECOND)).thenThrow(original);
        when(writer.write(any(AcquisitionManifest.class))).thenThrow(manifestFailure);

        var error = assertThrows(IllegalStateException.class, () -> service.download(START, END));

        assertSame(original, error);
        assertArrayEquals(new Throwable[] { manifestFailure }, error.getSuppressed());
        var saved = ArgumentCaptor.forClass(AcquisitionRun.class);
        var order = inOrder(repository, writer);
        order.verify(repository).save(saved.capture());
        order.verify(writer).write(manifest(saved.getValue().runId(), "failed", "Download failed.",
                List.of(ManifestFile.of(RAW_FIRST, FIRST, PAYLOAD.contentType()))));
        verifyNoMoreInteractions(repository);
        verifyNoInteractions(loader);
    }

    @Test
    void suppressesResultUpdateFailureAfterWritingManifestAndRethrowsOriginal() {
        stubFirstChunk();
        var original = new IllegalStateException("Download failed.");
        var stateFailure = new IllegalStateException("Run result update failed.");
        when(fetcher.fetch(STATION, SECOND)).thenThrow(original);
        doThrow(stateFailure).when(repository).markResult(any(UUID.class), eq("failed"), eq(COMPLETED));

        var error = assertThrows(IllegalStateException.class, () -> service.download(START, END));

        assertSame(original, error);
        assertArrayEquals(new Throwable[] { stateFailure }, error.getSuppressed());
        var saved = ArgumentCaptor.forClass(AcquisitionRun.class);
        var order = inOrder(repository, writer);
        order.verify(repository).save(saved.capture());
        UUID id = saved.getValue().runId();
        order.verify(writer).write(manifest(id, "failed", "Download failed.",
                List.of(ManifestFile.of(RAW_FIRST, FIRST, PAYLOAD.contentType()))));
        order.verify(repository).markResult(id, "failed", COMPLETED);
        verifyNoInteractions(loader);
    }

    @Test
    void rejectsPlanningFailureBeforeCallingAnyDependency() {
        assertThrows(IllegalArgumentException.class,
                () -> service.download(LocalDate.MAX.minusDays(1), LocalDate.MAX));

        verifyNoInteractions(inventory, fetcher, repository, rawStore, writer, loader, clock);
    }

    @Test
    void rejectsNullDependencies() {
        Clock fixed = Clock.fixed(REQUESTED, ZoneOffset.UTC);
        assertThrows(IllegalArgumentException.class,
                () -> new AcquisitionService(null, fetcher, repository, rawStore, writer, loader, fixed));
        assertThrows(IllegalArgumentException.class,
                () -> new AcquisitionService(inventory, null, repository, rawStore, writer, loader, fixed));
        assertThrows(IllegalArgumentException.class,
                () -> new AcquisitionService(inventory, fetcher, null, rawStore, writer, loader, fixed));
        assertThrows(IllegalArgumentException.class,
                () -> new AcquisitionService(inventory, fetcher, repository, null, writer, loader, fixed));
        assertThrows(IllegalArgumentException.class,
                () -> new AcquisitionService(inventory, fetcher, repository, rawStore, null, loader, fixed));
        assertThrows(IllegalArgumentException.class,
                () -> new AcquisitionService(inventory, fetcher, repository, rawStore, writer, null, fixed));
        assertThrows(IllegalArgumentException.class,
                () -> new AcquisitionService(inventory, fetcher, repository, rawStore, writer, loader, null));
    }

    private void stubFirstChunk() {
        when(inventory.importStationInventory()).thenReturn(STATION_DB_ID);
        when(clock.instant()).thenReturn(REQUESTED.plusNanos(789), COMPLETED.plusNanos(321));
        when(fetcher.fetch(STATION, FIRST)).thenReturn(PAYLOAD);
        when(rawStore.store(eq(STATION), any(UUID.class), eq(FIRST), eq(PAYLOAD))).thenReturn(RAW_FIRST);
    }

    private AcquisitionManifest manifest(UUID id, String result, String error, List<ManifestFile> files) {
        return new AcquisitionManifest(AcquisitionManifest.CONTRACT_ID, id, STATION, START, END,
                REQUESTED, COMPLETED, result, error, "AEMET", 2, files.size(), files);
    }
}
