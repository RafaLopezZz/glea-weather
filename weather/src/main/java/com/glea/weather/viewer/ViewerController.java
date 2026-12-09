package com.glea.weather.viewer;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.NoSuchFileException;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.HexFormat;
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
    static final Pattern FIGURE_ID = Pattern.compile("F[1-9][0-9]{0,2}");
    private static final Pattern FIGURE_FILE = Pattern.compile("(F[1-9][0-9]{0,2})\\.(svg|png)");
    private static final Map<String, MediaType> FIGURE_TYPES = Map.of("svg", MediaType.valueOf("image/svg+xml"),
            "png", MediaType.IMAGE_PNG);
    // Una figura servida sola no puede ejecutar scripts ni cargar recursos externos.
    private static final String SVG_POLICY = "default-src 'none'; style-src 'unsafe-inline'; sandbox";
    private static final List<String> ESTIMATE_CODES = List.of("missing_input", "no_published_data",
            "lead_not_supported", "already_observed");

    private final Path root;
    private final Path figuresRoot;
    private final JsonMapper json;
    private final ObjectReader estimateJson;

    ViewerController(@Value("${glea.viewer-root}") String root, @Value("${glea.figures-root}") String figuresRoot,
            JsonMapper json) {
        this.root = Path.of(root).toAbsolutePath().normalize();
        this.figuresRoot = Path.of(figuresRoot).toAbsolutePath().normalize();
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

    @GetMapping("/figures")
    ResponseEntity<byte[]> figures() throws IOException {
        byte[] bytes = figureIndexBytes();
        figureIndex(bytes);
        return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).body(bytes);
    }

    @GetMapping("/figures/{file}")
    ResponseEntity<byte[]> figure(@PathVariable String file) throws IOException {
        var requested = FIGURE_FILE.matcher(file);
        if (!requested.matches()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        }
        String format = requested.group(2);
        JsonNode entry = null;
        for (JsonNode figure : figureIndex(figureIndexBytes())) {
            if (requested.group(1).equals(figure.path("id").stringValue())) {
                entry = figure;
                break;
            }
        }
        if (entry == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        }
        // La ruta sale del índice, no de la petición.
        String name = entry.path("files").path(format).stringValue();
        String digest = entry.path("sha256").path(format).stringValue();
        if (name == null || !name.equals(entry.path("id").stringValue() + "." + format) || digest == null) {
            throw new IllegalStateException("The figure index entry is invalid.");
        }
        byte[] bytes;
        try {
            bytes = read(figuresRoot, Path.of(name));
        } catch (NoSuchFileException e) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        }
        if (!digest.equals(sha256(bytes))) {
            throw new IllegalStateException("The figure does not match its recorded hash.");
        }
        var response = ResponseEntity.ok().contentType(FIGURE_TYPES.get(format))
                .header("X-Content-Type-Options", "nosniff");
        if ("svg".equals(format)) {
            response.header("Content-Security-Policy", SVG_POLICY);
        }
        return response.body(bytes);
    }

    private byte[] figureIndexBytes() throws IOException {
        try {
            return read(figuresRoot, Path.of("index.json"));
        } catch (NoSuchFileException e) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        }
    }

    private JsonNode figureIndex(byte[] bytes) {
        JsonNode index = estimateJson.readTree(bytes);
        JsonNode figures = index.path("figures");
        if (!index.isObject() || index.path("version").intValue() != 1 || !index.path("version").isInt()
                || !figures.isArray()) {
            throw new IllegalStateException("The figure index is invalid.");
        }
        for (JsonNode figure : figures) {
            String id = figure.path("id").stringValue();
            if (id == null || !FIGURE_ID.matcher(id).matches()) {
                throw new IllegalStateException("The figure index is invalid.");
            }
        }
        return figures;
    }

    private static String sha256(byte[] bytes) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    private static void validateEstimate(JsonNode estimate, String variable) {
        // El exportador valida el esquema completo; aquí se comprueban la forma externa, los campos 1.2.0 y el contexto.
        JsonNode verification = estimate.path("verification");
        JsonNode lead = estimate.path("leadDays");
        JsonNode role = estimate.path("targetRole");
        if (!estimate.isObject() || estimate.size() != 14 || !estimate.path("inputs").isArray()
                || !estimate.path("predictions").isArray() || !(verification.isNull() || verification.isObject())
                || List.of("estimateId", "acquisitionRunId", "trainingRunId", "issuedAt", "dataCutoff", "targetDate",
                        "expectedPublication").stream().anyMatch(field -> estimate.path(field).stringValue() == null)
                || !lead.isInt() || lead.intValue() < 2 || lead.intValue() > 5
                || !(role.isNull() || "today".equals(role.stringValue()) || "tomorrow".equals(role.stringValue()))
                || !"Ridge-M1".equals(estimate.path("referenceModel").stringValue())) {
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
                && ESTIMATE_CODES.contains(code)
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
        return read(root, relativePath);
    }

    private static byte[] read(Path base, Path relativePath) throws IOException {
        Path file = base.resolve(relativePath).normalize();
        if (!file.startsWith(base)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        }
        // Comprueba también el destino real para no seguir enlaces fuera de la raíz.
        Path target = file.toRealPath();
        if (!target.startsWith(base.toRealPath())) {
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
