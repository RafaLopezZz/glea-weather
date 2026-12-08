package com.glea.weather.acquisition;

/**
 * Estado de una ejecución; el resultado puede ser {@code null} hasta que termine la descarga.
 */
public record RunState(String result, String persistenceStatus) {
}
