package com.glea.weather.acquisition;

import com.glea.weather.raw.StoredRawFile;

import java.time.LocalDate;

/**
 * Un fichero original dentro del manifiesto de adquisición.
 * Aplica las mismas reglas que la tabla raw_files para que manifiesto y BD no se contradigan.
 */
public record ManifestFile(
        String relativePath,
        LocalDate chunkStart,
        LocalDate chunkEnd,
        long byteSize,
        String sha256,
        String contentType) {

    public ManifestFile {
        if (relativePath == null || relativePath.isBlank()) {
            throw new IllegalArgumentException("La ruta relativa es obligatoria.");
        }
        // Reutiliza la validación del tramo [inicio, fin): obligatorio e inicio < fin.
        new DateChunk(chunkStart, chunkEnd);
        if (byteSize <= 0) {
            throw new IllegalArgumentException("El tamaño en bytes debe ser mayor que cero.");
        }
        if (sha256 == null || !sha256.matches("[0-9a-f]{64}")) {
            throw new IllegalArgumentException("El SHA-256 debe tener 64 caracteres hexadecimales en minúscula.");
        }
        // contentType puede ser null: AEMET no lo declaró (desconocido no es lo mismo que inventado).
    }

    public static ManifestFile of(StoredRawFile storedRawFile, DateChunk chunk, String contentType) {
        if (storedRawFile == null || chunk == null) {
            throw new IllegalArgumentException("El fichero almacenado y el tramo son obligatorios.");
        }
        return new ManifestFile(
                storedRawFile.relativePath(),
                chunk.start(),
                chunk.end(),
                storedRawFile.byteSize(),
                storedRawFile.sha256(),
                contentType);
    }
}
