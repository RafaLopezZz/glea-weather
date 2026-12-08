package com.glea.weather.cli;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.util.UUID;
import java.util.stream.Stream;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.Arguments;
import org.junit.jupiter.params.provider.MethodSource;
import org.springframework.boot.DefaultApplicationArguments;

import com.glea.weather.acquisition.AcquisitionService;
import com.glea.weather.acquisition.RunLoader;

class GleaWeatherCommandTest {

    private static final UUID RUN_ID = UUID.fromString("12345678-9abc-4def-8123-456789abcdef");
    private static final LocalDate START = LocalDate.of(2020, 1, 1);
    private static final LocalDate END = LocalDate.of(2020, 2, 1);
    private static final String START_ARG = "--start=" + START;
    private static final String END_ARG = "--end=" + END;
    private static final String RECOVER_ARG = "--recover=" + RUN_ID;

    private final AcquisitionService service = mock(AcquisitionService.class);
    private final RunLoader loader = mock(RunLoader.class);
    private final ByteArrayOutputStream stdout = new ByteArrayOutputStream();
    private final ByteArrayOutputStream stderr = new ByteArrayOutputStream();
    private final GleaWeatherCommand command = new GleaWeatherCommand(service, loader,
            new PrintStream(stdout, false, StandardCharsets.UTF_8),
            new PrintStream(stderr, false, StandardCharsets.UTF_8));

    @Test
    void showsHelpOnStdoutWithoutArguments() {
        run();

        assertHelp(stdout);
        assertEquals(0, stderr.size());
        verifyNoInteractions(service, loader);
    }

    @Test
    void acceptsServeAloneWithoutPrintingOrCallingEitherDependency() {
        run("--serve");

        assertEquals(0, stdout.size());
        assertEquals(0, stderr.size());
        verifyNoInteractions(service, loader);
    }

    @ParameterizedTest
    @MethodSource("invalidArguments")
    void rejectsInvalidArgumentsBeforeCallingEitherDependency(String[] args) {
        assertThrows(IllegalArgumentException.class, () -> run(args));

        assertHelp(stderr);
        assertEquals(0, stdout.size());
        verifyNoInteractions(service, loader);
    }

    static Stream<Arguments> invalidArguments() {
        return Stream.of(
                invalid("--download", "--start=not-a-date", END_ARG),
                invalid("--download", START_ARG, "--end=2020-02-30"),
                invalid("--download", "--start=+02020-01-01", END_ARG),
                invalid("--download", "--start=2020-02-01", END_ARG),
                invalid("--download", "--start=2020-03-01", END_ARG),
                invalid("--download", END_ARG),
                invalid("--download", START_ARG),
                invalid("--download", "--start", END_ARG),
                invalid("--download", START_ARG, END_ARG, RECOVER_ARG),
                invalid("--recover"),
                invalid("--recover="),
                invalid("--recover=invalid"),
                invalid("--recover=1-1-1-1-1"),
                invalid("--download", START_ARG, END_ARG, "--unknown"),
                invalid("--spring.datasource.url=jdbc:postgresql://nohost/x", "--download",
                        "--start=2010-01-01", "--end=2010-06-01"),
                invalid(RECOVER_ARG, "extra"),
                invalid(RECOVER_ARG, START_ARG),
                invalid(START_ARG, END_ARG),
                invalid("--download=true", START_ARG, END_ARG),
                invalid("--download", START_ARG, END_ARG, START_ARG),
                invalid("--serve", "--download", START_ARG, END_ARG),
                invalid(RECOVER_ARG, "--serve"),
                invalid("--serve", "--serve"),
                invalid("--serve=true"));
    }

    private static Arguments invalid(String... args) {
        return Arguments.of((Object) args);
    }

    @Test
    void downloadsRequestedDatesAndPrintsRunId() {
        when(service.download(START, END)).thenReturn(RUN_ID);

        run(START_ARG, "--download", END_ARG);

        verify(service).download(START, END);
        verifyNoInteractions(loader);
        assertTrue(stdout.toString(StandardCharsets.UTF_8).contains("run_id=" + RUN_ID));
        assertEquals(0, stderr.size());
    }

    @Test
    void recoversRequestedRunAndPrintsResult() {
        run(RECOVER_ARG);

        verify(loader).load(RUN_ID);
        verifyNoInteractions(service);
        assertTrue(stdout.toString(StandardCharsets.UTF_8).contains("Ejecución persistida: " + RUN_ID));
        assertEquals(0, stderr.size());
    }

    @Test
    void propagatesDownloadFailureWithoutPrintingHelpOrSuccess() {
        var failure = new IllegalArgumentException("Download failed.");
        when(service.download(START, END)).thenThrow(failure);

        assertSame(failure, assertThrows(IllegalArgumentException.class, () -> run("--download", START_ARG, END_ARG)));
        assertEquals(0, stdout.size());
        assertEquals(0, stderr.size());
    }

    @Test
    void propagatesRecoveryFailureWithoutPrintingHelpOrSuccess() {
        var failure = new IllegalStateException("Recovery failed.");
        doThrow(failure).when(loader).load(RUN_ID);

        assertSame(failure, assertThrows(IllegalStateException.class, () -> run(RECOVER_ARG)));
        assertEquals(0, stdout.size());
        assertEquals(0, stderr.size());
    }

    private void run(String... args) {
        command.run(new DefaultApplicationArguments(args));
    }

    private static void assertHelp(ByteArrayOutputStream output) {
        String help = output.toString(StandardCharsets.UTF_8);
        assertTrue(help.contains("Uso:"));
        assertTrue(help.contains("--download --start=AAAA-MM-DD --end=AAAA-MM-DD"));
        assertTrue(help.contains("--recover=<run_id>"));
        assertTrue(help.contains("--serve"));
        assertTrue(help.contains("La configuración (base de datos, clave de AEMET y GLEA_RAW_ROOT) solo se toma de .env o de variables de entorno."));
        assertTrue(help.contains("No se aceptan opciones de Spring en la línea de comandos."));
    }
}
