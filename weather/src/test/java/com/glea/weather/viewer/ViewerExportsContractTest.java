package com.glea.weather.viewer;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.tuple;

import java.io.IOException;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.assertj.MockMvcTester;

import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/** Sirve los ficheros reales del repositorio con la configuración por defecto y los valida contra el contrato. */
@WebMvcTest
@TestPropertySource(properties = "spring.main.web-application-type=servlet")
class ViewerExportsContractTest {

    static final Path OPENAPI = Path.of("../docs/viewer/openapi-v1.json");
    private static final Path STORY_SCHEMA = Path.of("../docs/viewer/story-index.schema.json");
    private static final Path STORY = Path.of("../analysis/reports/figures/story");
    private static final String QUERY = "?stationId=7211B&horizonDays=1&variable=";
    private static final JsonMapper JSON = JsonMapper.builder().build();

    @Autowired
    MockMvcTester mvc;

    @Test
    void theContractIsVersion130() throws IOException {
        assertThat(ContractSchema.load(OPENAPI).root().at("/info/version").stringValue()).isEqualTo("1.3.0");
    }

    @ParameterizedTest
    @ValueSource(strings = { "tmin", "tmax" })
    void servesTheRealEstimateHistoryValidAgainstTheContract(String variable) throws IOException {
        JsonNode history = get("/estimates", "/api/v1/estimates" + QUERY + variable);

        List<JsonNode> estimates = new ArrayList<>();
        history.path("estimates").forEach(estimates::add);
        // La primera emisión (retrospectiva, anterior a 1.2.0) y las de hoy y mañana del 8-dic.
        assertThat(estimates).extracting(e -> e.path("targetDate").stringValue(),
                e -> e.path("targetRole").isNull() ? null : e.path("targetRole").stringValue(),
                e -> e.path("leadDays").intValue())
                .contains(tuple("2026-12-07", null, 2), tuple("2026-12-08", "today", 3),
                        tuple("2026-12-09", "tomorrow", 4));
        for (JsonNode estimate : estimates) {
            assertThat(estimate.path("context").path("variable").stringValue()).isEqualTo(variable);
            assertThat(estimate.path("referenceModel").stringValue()).isEqualTo("Ridge-M1");
        }
    }

    @ParameterizedTest
    @ValueSource(strings = { "tmin", "tmax" })
    void servesTheRealLatestEstimateValidAgainstTheContract(String variable) throws IOException {
        JsonNode latest = get("/estimates/latest", "/api/v1/estimates/latest" + QUERY + variable);
        JsonNode history = get("/estimates", "/api/v1/estimates" + QUERY + variable);
        assertThat(latest).isEqualTo(history.path("estimates").get(0));
    }

    @ParameterizedTest
    @ValueSource(strings = { "/leadDays=6", "/leadDays=1", "/targetRole=\"yesterday\"", "/referenceModel=\"M0\"",
            "/predictions/2/modelSha256=\"abc\"", "/predictions/0/modelSha256=null", "/issuedAt=\"8-dic\"" })
    void theValidatorRejectsARealEstimateOutsideTheContract(String change) throws IOException {
        JsonNode estimate = get("/estimates/latest", "/api/v1/estimates/latest" + QUERY + "tmin");
        String pointer = change.substring(0, change.indexOf('='));
        JsonNode value = JSON.readTree(change.substring(change.indexOf('=') + 1));
        JsonNode parent = estimate.at(pointer.substring(0, pointer.lastIndexOf('/')));
        String key = pointer.substring(pointer.lastIndexOf('/') + 1);
        if (parent instanceof ObjectNode object) {
            object.set(key, value);
        } else {
            ((ArrayNode) parent).set(Integer.parseInt(key), value);
        }
        assertThat(ContractSchema.load(OPENAPI).errors("/components/schemas/Estimate", estimate)).isNotEmpty();
    }

    @Test
    void servesTheRealFigureIndexValidAgainstTheContract() throws IOException {
        // El contrato remite a story-index.schema.json; se comprueba también directamente con ese esquema.
        JsonNode index = get("/figures", "/api/v1/figures");
        assertThat(ContractSchema.load(STORY_SCHEMA).errors("", index)).isEmpty();
        assertThat(index.path("figures").size()).isEqualTo(7);
    }

    @ParameterizedTest
    @ValueSource(strings = { "{\"version\":2,\"figures\":[]}", "{\"version\":1,\"figures\":[]}",
            "{\"version\":1,\"figures\":[{\"id\":\"../x\"}]}" })
    void theValidatorRejectsAnIndexOutsideTheReferencedSchema(String index) throws IOException {
        assertThat(ContractSchema.load(OPENAPI).responseErrors("/figures", 200, "application/json", Map.of(),
                index.getBytes(StandardCharsets.UTF_8))).isNotEmpty();
    }

    @Test
    void servesEveryRealFigureWithItsTypeAndRecordedHash() throws IOException {
        JsonNode index = JSON.readTree(Files.readAllBytes(STORY.resolve("index.json")));
        for (JsonNode figure : index.path("figures")) {
            for (String format : List.of("svg", "png")) {
                String name = figure.path("files").path(format).stringValue();
                var result = mvc.get().uri("/api/v1/figures/" + name).exchange();
                assertThat(ContractSchema.load(OPENAPI).responseErrors("/figures/{file}", result)).isEmpty();
                assertThat(result).hasStatusOk()
                        .hasContentType("svg".equals(format) ? "image/svg+xml" : MediaType.IMAGE_PNG_VALUE)
                        .hasHeader("X-Content-Type-Options", "nosniff");
                byte[] body = result.getResponse().getContentAsByteArray();
                assertThat(ViewerFiguresTest.sha256(body)).isEqualTo(figure.path("sha256").path(format).stringValue());
                assertThat(body).isEqualTo(Files.readAllBytes(STORY.resolve(name)));
            }
        }
    }

    @ParameterizedTest
    @ValueSource(strings = { "F9.svg", "F1.gif", "..%2FF1.svg", "..%5CF1.svg" })
    void figureErrorsFollowTheContract(String name) throws IOException {
        var result = mvc.get().uri(URI.create("/api/v1/figures/" + name)).exchange();
        assertThat(result.getResponse().getStatus()).isIn(400, 404);
        assertThat(ContractSchema.load(OPENAPI).responseErrors("/figures/{file}", result)).isEmpty();
    }

    /** GET de una operación del contrato; valida estado, tipo, cabeceras y cuerpo de la respuesta. */
    private JsonNode get(String operation, String uri) throws IOException {
        var result = mvc.get().uri(uri).exchange();
        assertThat(result).hasStatusOk().hasContentType(MediaType.APPLICATION_JSON);
        assertThat(ContractSchema.load(OPENAPI).responseErrors(operation, result)).isEmpty();
        return JSON.readTree(result.getResponse().getContentAsByteArray());
    }
}
