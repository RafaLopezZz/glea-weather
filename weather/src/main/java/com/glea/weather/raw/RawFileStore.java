package com.glea.weather.raw;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.UUID;
import java.util.regex.Pattern;

import com.glea.weather.acquisition.DateChunk;
import com.glea.weather.aemet.AemetPayload;

/**
 * Almacén inmutable de las respuestas originales de AEMET.
 * Estructura: {@code <root>/<station>/<run_id>/<start>_<end>.json}.
 * Cada fichero se escribe una sola vez: los bytes se guardan en un fichero
 * temporal del mismo directorio, se fuerza su escritura en disco y se renombra
 * en un único paso atómico. Así, una interrupción nunca deja un fichero
 * truncado con el nombre definitivo.
 */
public class RawFileStore {

    private static final Pattern STATION_ID = Pattern.compile("[A-Za-z0-9]{1,20}");

    private final Path root;

    public RawFileStore(Path root) {
        if (root == null) {
            throw new IllegalArgumentException("RAW root is required.");
        }
        this.root = root.toAbsolutePath().normalize();
    }

    /**
     * Ruta relativa al directorio raíz de RAW. Siempre usa '/' para ser portable
     * y ajustarse a raw_files.
     */
    static String relativePath(String stationId, UUID runId, DateChunk chunk) {
        if (stationId == null || !STATION_ID.matcher(stationId).matches()) {
            throw new IllegalArgumentException("Invalid station identifier.");
        }
        if (runId == null || chunk == null) {
            throw new IllegalArgumentException("Run and chunk are required.");
        }
        return stationId + "/" + runId + "/" + chunk.start() + "_" + chunk.end() + ".json";
    }

    /**
     * Escribe el contenido una sola vez y devuelve su ruta relativa, tamaño y SHA-256.
     *
     * @throws IllegalStateException si el fichero ya existe (nunca se sobrescriben
     *                               los originales)
     * @throws UncheckedIOException  si falla la escritura en disco; no queda ningún
     *                               fichero con el nombre definitivo
     */
    public StoredRawFile store(String stationId, UUID runId, DateChunk chunk, AemetPayload payload) {
        if (payload == null) {
            throw new IllegalArgumentException("Payload is required.");
        }
        String relative = relativePath(stationId, runId, chunk);
        Path target = resolve(relative);
        if (Files.exists(target)) {
            throw new IllegalStateException("RAW file already exists; originals are never overwritten: " + relative);
        }

        byte[] bytes = payload.body();
        try {
            AtomicFiles.writeNew(target, bytes);
        } catch (UncheckedIOException exception) {
            throw new UncheckedIOException("Could not store RAW file " + relative, exception.getCause());
        }
        return new StoredRawFile(relative, bytes.length, sha256(bytes));
    }

    /**
     * Vuelve a calcular el SHA-256 de un fichero guardado y lo compara con el valor esperado.
     */
    public boolean verify(StoredRawFile expected) {
        Path file = resolve(expected.relativePath());
        try {
            byte[] bytes = Files.readAllBytes(file);
            return bytes.length == expected.byteSize() && sha256(bytes).equals(expected.sha256());
        } catch (IOException exception) {
            return false;
        }
    }

    /**
     * Lee el original una sola vez y devuelve los mismos bytes cuyo tamaño y SHA-256 ha verificado.
     *
     * @throws IllegalStateException si no se puede leer el original o no coincide con lo esperado
     */
    public byte[] readVerified(StoredRawFile expected) {
        Path file = resolve(expected.relativePath());
        byte[] bytes;
        try {
            bytes = Files.readAllBytes(file);
        } catch (IOException exception) {
            throw new IllegalStateException("Could not read RAW file " + expected.relativePath(), exception);
        }
        if (bytes.length != expected.byteSize() || !sha256(bytes).equals(expected.sha256())) {
            throw new IllegalStateException("RAW file does not match the manifest: " + expected.relativePath());
        }
        return bytes;
    }

    /** SHA-256 en hexadecimal con minúsculas, el formato exigido por raw_files. */
    static String sha256(byte[] bytes) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException("SHA-256 is not available.", exception);
        }
    }

    /**
     * Resuelve una ruta relativa y la rechaza si apunta fuera del directorio raíz.
     */
    private Path resolve(String relative) {
        Path resolved = root.resolve(relative).normalize();
        if (!resolved.startsWith(root)) {
            throw new IllegalArgumentException("Path escapes the RAW root.");
        }
        return resolved;
    }
}
