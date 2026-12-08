package com.glea.weather.aemet;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;

/** Separa el inicio de las peticiones a AEMET ejecutadas en un solo hilo. */
public final class RequestPacer {

    /** Define cómo se realiza la espera entre peticiones. */
    @FunctionalInterface
    public interface Sleeper {
        /**
         * Espera durante la duración indicada.
         *
         * @param duration duración de la espera
         */
        void sleep(Duration duration);
    }

    private final Duration minInterval;
    private final Clock clock;
    private final Sleeper sleeper;
    private Instant lastStart;

    /**
     * Crea un regulador para espaciar el inicio de las peticiones.
     *
     * @param minInterval intervalo mínimo entre inicios; cero desactiva la espera
     * @param clock reloj con el que se miden los inicios
     * @param sleeper mecanismo utilizado para esperar
     * @throws IllegalArgumentException si algún argumento es nulo o el intervalo es negativo
     */
    public RequestPacer(Duration minInterval, Clock clock, Sleeper sleeper) {
        if (minInterval == null || clock == null || sleeper == null) {
            throw new IllegalArgumentException("Minimum interval, clock, and sleeper are required.");
        }
        if (minInterval.isNegative()) {
            throw new IllegalArgumentException("Minimum interval must not be negative.");
        }
        this.minInterval = minInterval;
        this.clock = clock;
        this.sleeper = sleeper;
    }

    /**
     * Antes de enviar una petición, espera lo que falte para cumplir el intervalo
     * mínimo y registra el nuevo inicio. Con intervalo cero no hace nada.
     */
    public void beforeRequest() {
        if (minInterval.isZero()) {
            return;
        }
        Instant now = clock.instant();
        if (lastStart != null) {
            Duration remaining = minInterval.minus(Duration.between(lastStart, now));
            if (remaining.isPositive()) {
                sleeper.sleep(remaining);
                now = clock.instant();
            }
        }
        lastStart = now;
    }

    /**
     * Crea un regulador con la espera desactivada.
     *
     * @return regulador que no espera entre peticiones
     */
    public static RequestPacer none() {
        return new RequestPacer(Duration.ZERO, Clock.systemUTC(), RequestPacer::sleep);
    }

    /**
     * Suspende el hilo actual y conserva su estado de interrupción si se interrumpe la espera.
     *
     * @param duration duración de la espera
     * @throws IllegalStateException si se interrumpe la espera
     */
    static void sleep(Duration duration) {
        try {
            Thread.sleep(duration);
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Interrupted while waiting to send an AEMET request.", exception);
        }
    }
}
