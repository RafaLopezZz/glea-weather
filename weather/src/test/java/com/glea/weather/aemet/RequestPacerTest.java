package com.glea.weather.aemet;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.List;

import org.junit.jupiter.api.Test;

class RequestPacerTest {

    @Test
    void rejectsNullMinInterval() {
        assertThrows(IllegalArgumentException.class,
                () -> new RequestPacer(null, new TestClock(), RequestPacer::sleep));
    }

    @Test
    void rejectsNullClock() {
        assertThrows(IllegalArgumentException.class,
                () -> new RequestPacer(Duration.ZERO, null, RequestPacer::sleep));
    }

    @Test
    void rejectsNullSleeper() {
        assertThrows(IllegalArgumentException.class,
                () -> new RequestPacer(Duration.ZERO, new TestClock(), null));
    }

    @Test
    void rejectsNegativeMinInterval() {
        assertThrows(IllegalArgumentException.class,
                () -> new RequestPacer(Duration.ofNanos(-1), new TestClock(), RequestPacer::sleep));
    }

    @Test
    void waitsOnlyForTheRemainingInterval() {
        TestClock clock = new TestClock();
        List<Duration> waits = new ArrayList<>();
        RequestPacer pacer = new RequestPacer(Duration.ofSeconds(2), clock, duration -> {
            waits.add(duration);
            clock.advance(duration);
        });

        pacer.beforeRequest();
        assertTrue(waits.isEmpty());

        clock.advance(Duration.ofMillis(500));
        pacer.beforeRequest();
        assertEquals(List.of(Duration.ofMillis(1500)), waits);

        clock.advance(Duration.ofSeconds(3));
        pacer.beforeRequest();
        assertEquals(List.of(Duration.ofMillis(1500)), waits);
    }

    @Test
    void measuresTheNextIntervalFromAfterSleeping() {
        TestClock clock = new TestClock();
        List<Duration> waits = new ArrayList<>();
        RequestPacer pacer = new RequestPacer(Duration.ofSeconds(2), clock, duration -> {
            waits.add(duration);
            clock.advance(duration);
        });

        pacer.beforeRequest();
        pacer.beforeRequest();
        clock.advance(Duration.ofSeconds(1));
        pacer.beforeRequest();

        assertEquals(List.of(Duration.ofSeconds(2), Duration.ofSeconds(1)), waits);
    }

    @Test
    void noneDoesNotSleepEvenWhenInterrupted() {
        RequestPacer pacer = RequestPacer.none();
        Thread.currentThread().interrupt();
        try {
            pacer.beforeRequest();
            pacer.beforeRequest();
            assertTrue(Thread.currentThread().isInterrupted());
        } finally {
            Thread.interrupted();
        }
    }

    @Test
    void defaultSleeperPreservesInterruptionAndFails() {
        RequestPacer pacer = new RequestPacer(Duration.ofSeconds(2),
                Clock.fixed(Instant.EPOCH, ZoneOffset.UTC), RequestPacer::sleep);
        pacer.beforeRequest();
        Thread.currentThread().interrupt();
        try {
            assertThrows(IllegalStateException.class, pacer::beforeRequest);
            assertTrue(Thread.currentThread().isInterrupted());
        } finally {
            Thread.interrupted();
        }
    }

    private static final class TestClock extends Clock {
        private Instant now = Instant.EPOCH;

        void advance(Duration duration) {
            now = now.plus(duration);
        }

        @Override
        public ZoneId getZone() {
            return ZoneOffset.UTC;
        }

        @Override
        public Clock withZone(ZoneId zone) {
            throw new UnsupportedOperationException();
        }

        @Override
        public Instant instant() {
            return now;
        }
    }
}
