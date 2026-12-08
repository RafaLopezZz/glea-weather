package com.glea.weather.acquisition;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;
import java.util.regex.Pattern;

import com.glea.weather.raw.AtomicFiles;

import tools.jackson.core.JacksonException;
import tools.jackson.databind.PropertyNamingStrategies;
import tools.jackson.databind.SerializationFeature;
import tools.jackson.databind.json.JsonMapper;

/**
 * Guarda y lee manifiestos de adquisición ({@link AcquisitionManifest}).
 * Estructura: {@code <root>/<stationId>/<runId>/manifest.json}.
 * Cada manifiesto se escribe una sola vez: se serializa como JSON en UTF-8,
 * se escribe en un fichero temporal del mismo directorio, se fuerza su
 * escritura
 * en disco y se renombra de forma atómica. Nunca se sobrescribe un manifiesto
 * existente.
 */
public class ManifestWriter {

    public static final String MANIFEST_FILE_NAME = "manifest.json";
    private static final Pattern STATION_ID = Pattern.compile("[A-Za-z0-9]{1,20}");

    private final Path root;
    private final JsonMapper jsonMapper;

    public ManifestWriter(Path root) {
        this(root, JsonMapper.builder()
                .propertyNamingStrategy(PropertyNamingStrategies.SNAKE_CASE)
                .enable(SerializationFeature.INDENT_OUTPUT)
                .build());
    }

    public ManifestWriter(Path root, JsonMapper jsonMapper) {
        if (root == null) {
            throw new IllegalArgumentException("Root directory is required.");
        }
        if (jsonMapper == null) {
            throw new IllegalArgumentException("JsonMapper is required.");
        }
        this.root = root.toAbsolutePath().normalize();
        this.jsonMapper = jsonMapper;
    }

    /**
     * Ruta relativa al directorio raíz. Siempre usa '/' para ser portable entre
     * sistemas.
     */
    static String relativePath(String stationId, UUID runId) {
        if (stationId == null || !STATION_ID.matcher(stationId).matches()) {
            throw new IllegalArgumentException("Invalid station identifier.");
        }
        if (runId == null) {
            throw new IllegalArgumentException("Run identifier is required.");
        }
        return stationId + "/" + runId + "/" + MANIFEST_FILE_NAME;
    }

    /**
     * Serializa el manifiesto como JSON en UTF-8 y lo escribe de forma atómica en
     * {@code <root>/<stationId>/<runId>/manifest.json}.
     *
     * @param manifest manifiesto que se va a escribir
     * @return ruta relativa del manifiesto escrito (por ejemplo,
     *         {@code 7211B/<run_id>/manifest.json})
     * @throws IllegalArgumentException si el manifiesto es nulo
     * @throws IllegalStateException    si el manifiesto ya existe o falla la
     *                                  serialización
     * @throws UncheckedIOException     si falla la escritura en disco
     */
    public String write(AcquisitionManifest manifest) {
        if (manifest == null) {
            throw new IllegalArgumentException("Manifest is required.");
        }

        byte[] bytes;
        try {
            bytes = jsonMapper.writeValueAsBytes(manifest);
        } catch (JacksonException exception) {
            throw new IllegalStateException("Could not serialize manifest.", exception);
        }

        String relative = relativePath(manifest.stationId(), manifest.runId());
        Path target = resolve(relative);
        if (Files.exists(target)) {
            throw new IllegalStateException(
                    "Manifest file already exists; manifests are never overwritten: " + relative);
        }

        try {
            AtomicFiles.writeNew(target, bytes);
        } catch (UncheckedIOException exception) {
            throw new UncheckedIOException("Could not store manifest file " + relative, exception.getCause());
        }

        return relative;
    }

    /**
     * Lee y deserializa el manifiesto de la estación y la ejecución indicadas desde
     * {@code <root>/<stationId>/<runId>/manifest.json}.
     *
     * @param stationId identificador de la estación
     * @param runId     UUID de la ejecución
     * @return manifiesto deserializado
     * @throws IllegalArgumentException si stationId no es válido o runId es nulo
     * @throws UncheckedIOException     si no se puede leer el fichero
     * @throws IllegalStateException    si el JSON no contiene un manifiesto válido
     *                                  con los identificadores solicitados
     */
    public AcquisitionManifest read(String stationId, UUID runId) {
        String relative = relativePath(stationId, runId);
        Path target = resolve(relative);

        byte[] bytes;
        try {
            bytes = Files.readAllBytes(target);
        } catch (IOException exception) {
            throw new UncheckedIOException("Could not read manifest file " + relative, exception);
        }

        AcquisitionManifest manifest;
        try {
            manifest = jsonMapper.readValue(bytes, AcquisitionManifest.class);
        } catch (JacksonException exception) {
            throw new IllegalStateException("Could not deserialize manifest file " + relative, exception);
        }
        if (manifest == null || !runId.equals(manifest.runId()) || !stationId.equals(manifest.stationId())) {
            throw new IllegalStateException("Manifest does not match the requested station and run: " + relative);
        }
        return manifest;
    }

    /**
     * Sobrecarga que permite leer el manifiesto con un runId en forma de cadena.
     */
    public AcquisitionManifest read(String stationId, String runId) {
        if (runId == null) {
            throw new IllegalArgumentException("Run identifier is required.");
        }
        try {
            return read(stationId, UUID.fromString(runId));
        } catch (IllegalArgumentException exception) {
            throw new IllegalArgumentException("Invalid run identifier UUID: " + runId, exception);
        }
    }

    /**
     * Resuelve una ruta relativa y la rechaza si apunta fuera del directorio raíz.
     */
    private Path resolve(String relative) {
        Path resolved = root.resolve(relative).normalize();
        if (!resolved.startsWith(root)) {
            throw new IllegalArgumentException("Path escapes the root directory.");
        }
        return resolved;
    }
}
