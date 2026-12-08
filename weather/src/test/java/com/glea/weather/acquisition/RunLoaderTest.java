package com.glea.weather.acquisition;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.verifyNoMoreInteractions;
import static org.mockito.Mockito.when;

import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.transaction.support.TransactionTemplate;

import com.glea.weather.raw.RawFileStore;
import com.glea.weather.raw.StoredRawFile;

class RunLoaderTest {

    private final UUID runId = UUID.randomUUID();
    private final AcquisitionRunRepository repository = mock(AcquisitionRunRepository.class);
    private final ManifestWriter manifestWriter = mock(ManifestWriter.class);
    private final RawFileStore rawFileStore = mock(RawFileStore.class);
    private final JdbcClient jdbc = mock(JdbcClient.class);
    private final TransactionTemplate transaction = mock(TransactionTemplate.class);
    private final RunLoader loader = new RunLoader(repository, manifestWriter, rawFileStore, jdbc, transaction,
            Clock.systemUTC());

    @Test
    void rejectsNullDependencies() {
        Clock clock = Clock.systemUTC();
        assertThrows(IllegalArgumentException.class,
                () -> new RunLoader(null, manifestWriter, rawFileStore, jdbc, transaction, clock));
        assertThrows(IllegalArgumentException.class,
                () -> new RunLoader(repository, null, rawFileStore, jdbc, transaction, clock));
        assertThrows(IllegalArgumentException.class,
                () -> new RunLoader(repository, manifestWriter, null, jdbc, transaction, clock));
        assertThrows(IllegalArgumentException.class,
                () -> new RunLoader(repository, manifestWriter, rawFileStore, null, transaction, clock));
        assertThrows(IllegalArgumentException.class,
                () -> new RunLoader(repository, manifestWriter, rawFileStore, jdbc, null, clock));
        assertThrows(IllegalArgumentException.class,
                () -> new RunLoader(repository, manifestWriter, rawFileStore, jdbc, transaction, null));
    }

    @Test
    void rejectsUnknownRunWithoutChangingItsState() {
        assertRejected(Optional.empty(), "run not found");
    }

    @Test
    void rejectsPreviouslyPersistedRunWithoutChangingItsState() {
        assertRejected(Optional.of(new RunState("complete", "complete")), "Run already persisted");
    }

    @Test
    void rejectsFailedDownloadWithoutChangingItsState() {
        assertRejected(Optional.of(new RunState("failed", "pending")), "download again with a new run");
    }

    @Test
    void rejectsUnfinishedDownloadWithoutChangingItsState() {
        assertRejected(Optional.of(new RunState(null, "pending")), "download again with a new run");
    }

    @Test
    void preservesOriginalFailureAndSuppressesFailureToUpdateState() {
        var original = new IllegalStateException("Manifest unavailable.");
        var secondary = new IllegalStateException("State update failed.");
        when(repository.findState(runId)).thenReturn(Optional.of(new RunState("complete", "pending")));
        when(manifestWriter.read("7211B", runId)).thenThrow(original);
        doThrow(secondary).when(repository).markPersistence(runId, "failed", null);

        var error = assertThrows(IllegalStateException.class, () -> loader.load(runId));

        assertSame(original, error);
        assertArrayEquals(new Throwable[] { secondary }, error.getSuppressed());
        verify(repository).markPersistence(runId, "failed", null);
        verifyNoInteractions(rawFileStore, jdbc, transaction);
    }

    @Test
    void rejectsManifestThatDoesNotMatchTheRunState() {
        when(repository.findState(runId)).thenReturn(Optional.of(new RunState("complete", "pending")));
        var date = LocalDate.of(2025, 1, 1);
        var manifest = new AcquisitionManifest(AcquisitionManifest.CONTRACT_ID, runId, "7211B", date,
                date.plusDays(1), Instant.EPOCH, Instant.EPOCH, "failed", "Download failed.", "AEMET",
                1, 0, List.of());
        when(manifestWriter.read("7211B", runId)).thenReturn(manifest);

        assertThrows(IllegalStateException.class, () -> loader.load(runId));

        verify(repository).markPersistence(runId, "failed", null);
        verifyNoInteractions(rawFileStore, jdbc, transaction);
    }

    @ParameterizedTest
    @ValueSource(strings = { "", "{\"marker\":1}", "[\"marker\"]", "[{\"marker\":}]", "[] {\"marker\":1}" })
    void rejectsInvalidRawJsonBeforeTheTransactionWithoutLeakingContent(String json) {
        when(repository.findState(runId)).thenReturn(Optional.of(new RunState("complete", "pending")));
        var date = LocalDate.of(2025, 1, 1);
        var chunk = new DateChunk(date, date.plusDays(1));
        var stored = new StoredRawFile("file.json", 1, "0".repeat(64));
        var manifest = new AcquisitionManifest(AcquisitionManifest.CONTRACT_ID, runId, "7211B", date,
                chunk.end(), Instant.EPOCH, Instant.EPOCH, "complete", null, "AEMET",
                1, 1, List.of(ManifestFile.of(stored, chunk, null)));
        when(manifestWriter.read("7211B", runId)).thenReturn(manifest);
        when(rawFileStore.readVerified(stored)).thenReturn(json.getBytes(StandardCharsets.US_ASCII));

        var error = assertThrows(IllegalStateException.class, () -> loader.load(runId));

        assertFalse(error.getMessage().contains("marker"));
        assertNull(error.getCause());
        verify(repository).markPersistence(runId, "failed", null);
        verifyNoInteractions(jdbc, transaction);
    }

    private void assertRejected(Optional<RunState> state, String message) {
        when(repository.findState(runId)).thenReturn(state);

        var error = assertThrows(IllegalStateException.class, () -> loader.load(runId));

        assertTrue(error.getMessage().contains(message));
        verify(repository).findState(runId);
        verifyNoMoreInteractions(repository);
        verifyNoInteractions(manifestWriter, rawFileStore, jdbc, transaction);
    }
}
