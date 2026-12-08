package com.glea.weather.cli;

import java.io.PrintStream;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.List;
import java.util.Set;
import java.util.UUID;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;

import com.glea.weather.acquisition.AcquisitionService;
import com.glea.weather.acquisition.RunLoader;

/** Valida las opciones de la línea de comandos. */
@Component
public class GleaWeatherCommand implements ApplicationRunner {

    private static final String HELP = """
            Uso:
              --download --start=AAAA-MM-DD --end=AAAA-MM-DD  Descarga y carga el periodo (fin exclusivo).
              --recover=<run_id>                            Recupera la carga de una ejecución.
              --serve                                       Sirve la API de lectura del visor; no descarga ni carga datos.
            La configuración (base de datos, clave de AEMET y GLEA_RAW_ROOT) solo se toma de .env o de variables de entorno. No se aceptan opciones de Spring en la línea de comandos.
            """;

    private final AcquisitionService service;
    private final RunLoader loader;
    private final PrintStream stdout;
    private final PrintStream stderr;

    /** Crea el comando con los servicios de descarga y recuperación y las salidas estándar. */
    @Autowired
    public GleaWeatherCommand(AcquisitionService service, RunLoader loader) {
        this(service, loader, System.out, System.err);
    }

    GleaWeatherCommand(AcquisitionService service, RunLoader loader, PrintStream stdout, PrintStream stderr) {
        this.service = service;
        this.loader = loader;
        this.stdout = stdout;
        this.stderr = stderr;
    }

    /** Muestra la ayuda sin argumentos y valida las opciones antes de descargar o recuperar una ejecución. */
    @Override
    public void run(ApplicationArguments args) {
        int argCount = args.getSourceArgs().length;
        if (argCount == 0) {
            stdout.print(HELP);
            return;
        }

        Set<String> options = args.getOptionNames();
        if (argCount != options.size() || !args.getNonOptionArgs().isEmpty()) {
            throw usageError("Each option must be supplied exactly once.");
        }

        if (argCount == 1 && "--serve".equals(args.getSourceArgs()[0])) {
            return;
        }

        if (options.equals(Set.of("download", "start", "end")) && args.getOptionValues("download").isEmpty()) {
            LocalDate start = date(value(args, "start"));
            LocalDate end = date(value(args, "end"));
            if (!start.isBefore(end)) {
                throw usageError("Period start must be before the exclusive end.");
            }
            stdout.println("run_id=" + service.download(start, end));
        } else if (options.equals(Set.of("recover"))) {
            UUID runId = runId(value(args, "recover"));
            loader.load(runId);
            stdout.println("Ejecución persistida: " + runId);
        } else {
            throw usageError("Invalid command options.");
        }
    }

    private String value(ApplicationArguments args, String option) {
        List<String> values = args.getOptionValues(option);
        if (values.size() != 1 || values.getFirst().isEmpty()) {
            throw usageError("Missing value for --" + option + ".");
        }
        return values.getFirst();
    }

    private LocalDate date(String value) {
        if (!value.matches("[0-9]{4}-[0-9]{2}-[0-9]{2}")) {
            throw usageError("Dates must use YYYY-MM-DD.");
        }
        try {
            return LocalDate.parse(value);
        } catch (DateTimeParseException exception) {
            throw usageError("Invalid calendar date.");
        }
    }

    private UUID runId(String value) {
        UUID id;
        try {
            id = UUID.fromString(value);
        } catch (IllegalArgumentException exception) {
            throw usageError("Invalid run UUID.");
        }
        if (!id.toString().equalsIgnoreCase(value)) {
            throw usageError("Invalid run UUID.");
        }
        return id;
    }

    private IllegalArgumentException usageError(String message) {
        stderr.print(HELP);
        return new IllegalArgumentException(message);
    }
}
