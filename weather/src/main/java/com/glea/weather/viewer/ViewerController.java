package com.glea.weather.viewer;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.NoSuchFileException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.util.MultiValueMap;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import tools.jackson.databind.DeserializationFeature;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectReader;
import tools.jackson.databind.json.JsonMapper;

/** Sirve los datos exportados del visor sin recalcularlos. */
@RestController
@RequestMapping("/api/v1")
@ConditionalOnWebApplication(type = ConditionalOnWebApplication.Type.SERVLET)
class ViewerController {

    static final Pattern RUN_ID = Pattern.compile("[a-z0-9-]{1,64}");

    private final Path root;
    private final JsonMapper json;
    private final ObjectReader estimateJson;

    ViewerController(@Value("${glea.viewer-root}") String root, JsonMapper json) {
        this.root = Path.of(root).toAbsolutePath().normalize();
        this.json = json;
        this.estimateJson = json.reader().with(DeserializationFeature.FAIL_ON_TRAILING_TOKENS,
                DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY);
    }

    @GetMapping("/runs")
    ResponseEntity<Map<String, List<JsonNode>>> runs(@RequestParam String stationId, @RequestParam String horizonDays,
            @RequestParam String split, @RequestParam String variable) throws IOException {
        validateContext(stationId, horizonDays, split, variable);
        List<JsonNode> matching = new ArrayList<>();
        for (JsonNode run : readRuns()) {
            if (matchesStationAndHorizon(run, stationId) && contains(run.path("splits"), split)
                    && contains(run.path("variables"), variable)) {
                matching.add(run);
            }
        }
        return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).body(Map.of("runs", matching));
    }

    @GetMapping("/runs/{runId}/{operation:predictions|evaluation}")
    ResponseEntity<byte[]> export(@PathVariable String runId, @PathVariable String operation,
            @RequestParam String stationId, @RequestParam String horizonDays, @RequestParam String split,
            @RequestParam String variable) throws IOException {
        validateContext(stationId, horizonDays, split, variable);
        if (!RUN_ID.matcher(runId).matches()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        }
        if (!isKnown(runId)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        }

        byte[] bytes;
        try {
            bytes = read(Path.of(runId, split, variable, operation + ".json"));
        } catch (NoSuchFileException e) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        }
        JsonNode context = json.readTree(bytes).path("context");
        if (!matchesStationAndHorizon(context, stationId) || !runId.equals(context.path("runId").stringValue())
                || !split.equals(context.path("split").stringValue())
                || !variable.equals(context.path("variable").stringValue())) {
            throw new IllegalStateException("Export context does not match the request.");
        }
        return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).body(bytes);
    }

    @GetMapping("/estimates/latest")
    ResponseEntity<byte[]> latestEstimate(@RequestParam MultiValueMap<String, String> params) throws IOException {
        return estimateExport(params, false);
    }

    @GetMapping("/estimates")
    ResponseEntity<byte[]> estimates(@RequestParam MultiValueMap<String, String> params) throws IOException {
        return estimateExport(params, true);
    }

    private ResponseEntity<byte[]> estimateExport(MultiValueMap<String, String> params, boolean history)
            throws IOException {
        List<String> variables = params.getOrDefault("variable", List.of());
        if (!List.of("7211B").equals(params.get("stationId")) || !List.of("1").equals(params.get("horizonDays"))
                || variables.size() != 1 || !List.of("tmin", "tmax").contains(variables.getFirst())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        }
        String variable = variables.getFirst();
        byte[] bytes;
        try {
            bytes = read(Path.of("estimates", variable, history ? "history.json" : "latest.json"));
        } catch (NoSuchFileException e) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        }

        JsonNode payload = estimateJson.readTree(bytes);
        if (history) {
            JsonNode estimates = payload.path("estimates");
            if (!payload.isObject() || payload.size() != 2 || !estimates.isArray()
                    || !validLastAttempt(payload.path("lastAttempt"))) {
                throw new IllegalStateException("The estimate history export is invalid.");
            }
            for (JsonNode estimate : estimates) {
                validateEstimate(estimate, variable);
            }
        } else {
            validateEstimate(payload, variable);
        }
        return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).body(bytes);
    }

    private static void validateEstimate(JsonNode estimate, String variable) {
        // El exportador valida el esquema completo; aquí se comprueban la forma externa y el contexto.
        JsonNode verification = estimate.path("verification");
        if (!estimate.isObject() || estimate.size() != 11 || !estimate.path("inputs").isArray()
                || !estimate.path("predictions").isArray() || !(verification.isNull() || verification.isObject())
                || List.of("estimateId", "acquisitionRunId", "trainingRunId", "issuedAt", "dataCutoff", "targetDate",
                        "expectedPublication").stream().anyMatch(field -> estimate.path(field).stringValue() == null)) {
            throw new IllegalStateException("The estimate export is invalid.");
        }
        JsonNode context = estimate.path("context");
        if (!context.isObject() || context.size() != 3 || !matchesStationAndHorizon(context, "7211B")
                || !variable.equals(context.path("variable").stringValue())) {
            throw new IllegalStateException("Estimate export context does not match the request.");
        }
    }

    private static boolean validLastAttempt(JsonNode attempt) {
        if (attempt.isNull()) {
            return true;
        }
        JsonNode reason = attempt.path("reason");
        JsonNode date = reason.path("date");
        JsonNode variable = reason.path("variable");
        String code = reason.path("code").stringValue();
        String missingVariable = variable.stringValue();
        return attempt.isObject() && attempt.size() == 3 && attempt.path("attemptedAt").stringValue() != null
                && attempt.path("message").stringValue() != null && reason.isObject() && reason.size() == 3
                && ("missing_input".equals(code) || "no_published_data".equals(code))
                && (date.isNull() || date.stringValue() != null)
                && (variable.isNull() || "tmin".equals(missingVariable) || "tmax".equals(missingVariable));
    }

    private static void validateContext(String stationId, String horizonDays, String split, String variable) {
        if (!"7211B".equals(stationId) || !"1".equals(horizonDays)
                || !List.of("test", "validation").contains(split) || !List.of("tmin", "tmax").contains(variable)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        }
    }

    private boolean isKnown(String runId) throws IOException {
        for (JsonNode run : readRuns()) {
            if (runId.equals(run.path("runId").stringValue())) {
                return true;
            }
        }
        return false;
    }

    private JsonNode readRuns() throws IOException {
        JsonNode runs = json.readTree(read(Path.of("runs.json"))).path("runs");
        if (!runs.isArray()) {
            throw new IllegalStateException("The viewer run index is invalid.");
        }
        return runs;
    }

    private byte[] read(Path relativePath) throws IOException {
        Path file = root.resolve(relativePath).normalize();
        if (!file.startsWith(root)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        }
        // Comprueba también el destino real para no seguir enlaces fuera de la raíz.
        Path target = file.toRealPath();
        if (!target.startsWith(root.toRealPath())) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        }
        return Files.readAllBytes(target);
    }

    private static boolean matchesStationAndHorizon(JsonNode node, String stationId) {
        JsonNode horizon = node.path("horizonDays");
        return stationId.equals(node.path("stationId").stringValue()) && horizon.isInt() && horizon.intValue() == 1;
    }

    private static boolean contains(JsonNode values, String expected) {
        if (values.isArray()) {
            for (JsonNode value : values) {
                if (expected.equals(value.stringValue())) {
                    return true;
                }
            }
        }
        return false;
    }
}
