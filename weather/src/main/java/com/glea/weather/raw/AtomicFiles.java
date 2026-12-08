package com.glea.weather.raw;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;

/**
 * Utilidad para escribir ficheros en disco de forma atómica.
 * Los bytes se escriben en un fichero temporal {@code .part} en el directorio de destino.
 * Se fuerza su escritura en disco (fsync) y se renombra el fichero en un único paso atómico.
 */
public final class AtomicFiles {

    private AtomicFiles() {
    }

    /**
     * Escribe {@code bytes} en {@code destination} de forma atómica.
     * Falla si el fichero ya existe: nunca se sobrescriben los originales.
     *
     * @param destination ruta del fichero de destino
     * @param bytes       bytes que se van a escribir
     * @throws IllegalArgumentException si destination o bytes es nulo, o si la ruta
     *                                  de destino no tiene directorio padre
     * @throws IllegalStateException    si el fichero de destino ya existe
     * @throws UncheckedIOException     si se produce un error de entrada o salida
     */
    public static void writeNew(Path destination, byte[] bytes) {
        if (destination == null) {
            throw new IllegalArgumentException("Destination is required.");
        }
        if (bytes == null) {
            throw new IllegalArgumentException("Bytes are required.");
        }
        Path parent = destination.getParent();
        if (parent == null) {
            throw new IllegalArgumentException("Destination must have a parent directory.");
        }
        if (Files.exists(destination)) {
            throw new IllegalStateException("File already exists; files are never overwritten: " + destination);
        }

        Path temporary = null;
        try {
            Files.createDirectories(parent);
            temporary = Files.createTempFile(parent, ".tmp-", ".part");
            try (FileChannel channel = FileChannel.open(temporary, StandardOpenOption.WRITE)) {
                ByteBuffer buffer = ByteBuffer.wrap(bytes);
                while (buffer.hasRemaining()) {
                    channel.write(buffer);
                }
                channel.force(true);
            }
            Files.move(temporary, destination, StandardCopyOption.ATOMIC_MOVE);
            temporary = null;
        } catch (IOException exception) {
            throw new UncheckedIOException("Could not write file atomically: " + destination, exception);
        } finally {
            if (temporary != null) {
                try {
                    Files.deleteIfExists(temporary);
                } catch (IOException ignored) {
                    // El error original es más útil que el fallo al borrar el fichero temporal.
                }
            }
        }
    }
}
