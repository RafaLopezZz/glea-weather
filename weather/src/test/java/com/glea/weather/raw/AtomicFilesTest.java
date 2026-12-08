package com.glea.weather.raw;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.stream.Stream;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class AtomicFilesTest {

    @TempDir
    Path tempDir;

    @Test
    void writesBytesAtomicallyAndLeavesNoTemporaryFiles() throws IOException {
        Path target = tempDir.resolve("sample.json");
        byte[] content = "{\"test\":true}".getBytes(StandardCharsets.UTF_8);

        AtomicFiles.writeNew(target, content);

        assertArrayEquals(content, Files.readAllBytes(target));
        try (Stream<Path> files = Files.list(tempDir)) {
            assertEquals(1, files.count());
        }
    }

    @Test
    void createsParentDirectoriesAutomatically() throws IOException {
        Path target = tempDir.resolve("nested/dir/deep/test.json");
        byte[] content = "hello".getBytes(StandardCharsets.UTF_8);

        AtomicFiles.writeNew(target, content);

        assertTrue(Files.exists(target));
        assertArrayEquals(content, Files.readAllBytes(target));
    }

    @Test
    void neverOverwritesAnExistingFile() throws IOException {
        Path target = tempDir.resolve("original.txt");
        byte[] original = "original".getBytes(StandardCharsets.UTF_8);
        byte[] updated = "updated".getBytes(StandardCharsets.UTF_8);

        AtomicFiles.writeNew(target, original);

        IllegalStateException error = assertThrows(IllegalStateException.class,
                () -> AtomicFiles.writeNew(target, updated));
        assertTrue(error.getMessage().contains("already exists"));
        assertArrayEquals(original, Files.readAllBytes(target));
    }

    @Test
    void validatesArguments() {
        assertThrows(IllegalArgumentException.class, () -> AtomicFiles.writeNew(null, new byte[] { 1 }));
        assertThrows(IllegalArgumentException.class, () -> AtomicFiles.writeNew(tempDir.resolve("a.txt"), null));
    }

    @Test
    void rejectsDestinationWithoutParent() {
        Path filesystemRoot = tempDir.toAbsolutePath().getRoot();

        assertThrows(IllegalArgumentException.class, () -> AtomicFiles.writeNew(filesystemRoot, new byte[] { 1 }));
    }
}
