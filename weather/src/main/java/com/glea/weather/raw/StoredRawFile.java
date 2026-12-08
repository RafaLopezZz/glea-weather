package com.glea.weather.raw;

/**
 * Datos del fichero escrito en disco: ruta relativa al directorio raíz de RAW
 * (siempre con '/'), tamaño y SHA-256.
 * Estos valores se registran en raw_files y en el manifiesto de la ejecución.
 */
public record StoredRawFile(String relativePath, long byteSize, String sha256) {
}
