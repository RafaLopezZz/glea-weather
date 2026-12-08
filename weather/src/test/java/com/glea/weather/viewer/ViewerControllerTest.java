package com.glea.weather.viewer;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.stream.Stream;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.Arguments;
import org.junit.jupiter.params.provider.MethodSource;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.springframework.test.web.servlet.assertj.MvcTestResult;

import tools.jackson.databind.json.JsonMapper;

@WebMvcTest
@TestPropertySource(properties = {
        "spring.main.web-application-type=servlet",
        "glea.viewer-origins=http://viewer.example:4200, http://other-viewer.example:4200"
})
class ViewerControllerTest {

    private static final String RUNS = "/api/v1/runs";
    private static final String RUN = RUNS + "/demo-1";
    private static final String QUERY = "?stationId=7211B&horizonDays=1&split=test&variable=tmin";
    private static final String VALIDATION_QUERY = QUERY.replace("split=test", "split=validation");
    private static final String ORIGIN = "http://viewer.example:4200";
    private static final String RUN_JSON = """
            {"runId":"%s","label":"Test run","createdAt":"2026-12-08T00:00:00Z",
             "stationId":"%s","horizonDays":%d,"splits":["%s"],"variables":["%s"]}""";
    private static final String PAYLOAD = """
            {
              "context": { "stationId":"7211B", "horizonDays":1, "split":"test", "variable":"tmin", "runId":"demo-1" },
              "period": {"from":"2024-01-01","to":"2025-12-31"},
              %s
            }
            """;
    private static final String PREDICTIONS = PAYLOAD.formatted("\"points\": []");
    private static final String METRIC = """
            {"model":"%s","available":false,"n":0,"maeC":null,"rmseC":null}""";
    private static final String EVALUATION = PAYLOAD.formatted("\"models\": [%s,%s,%s], \"comparisons\": []"
            .formatted(METRIC.formatted("M0"), METRIC.formatted("M1"), METRIC.formatted("M2")));
    private static final JsonMapper JSON = JsonMapper.builder().build();

    @TempDir
    static Path root;

    @Autowired
    MockMvcTester mvc;

    @DynamicPropertySource
    static void viewerRoot(DynamicPropertyRegistry registry) {
        registry.add("glea.viewer-root", () -> root.toString());
    }

    @BeforeEach
    void exportFixtures() throws IOException {
        Files.writeString(root.resolve("runs.json"), """
                {"runs":[%s,%s,%s,%s,%s]}
                """.formatted(run("demo-1", "7211B", 1, "test", "tmin"),
                run("station", "other", 1, "test", "tmin"),
                run("horizon", "7211B", 2, "test", "tmin"),
                run("split", "7211B", 1, "validation", "tmin"),
                run("variable", "7211B", 1, "test", "tmax")));
        Files.createDirectories(root.resolve("demo-1/test/tmin"));
        Files.writeString(predictionsFile(), PREDICTIONS);
        Files.writeString(root.resolve("demo-1/test/tmin/evaluation.json"), EVALUATION);
        Files.createDirectories(root.resolve("split/validation/tmin"));
        Files.writeString(root.resolve("split/validation/tmin/predictions.json"), validationPayload(PREDICTIONS));
        Files.writeString(root.resolve("split/validation/tmin/evaluation.json"), validationPayload(EVALUATION));
    }

    @Test
    void listsOnlyRunsMatchingTheContext() {
        var result = mvc.get().uri(RUNS + QUERY).exchange();
        assertThat(result).hasStatusOk().hasContentType(MediaType.APPLICATION_JSON);
        assertThat(JSON.readTree(result.getResponse().getContentAsByteArray())).isEqualTo(
                JSON.readTree("{\"runs\":[" + run("demo-1", "7211B", 1, "test", "tmin") + "]}"));
    }

    @Test
    void listsOnlyRunsDeclaringValidationForTheRequestedContext() {
        var result = mvc.get().uri(RUNS + VALIDATION_QUERY).exchange();
        assertThat(result).hasStatusOk().hasContentType(MediaType.APPLICATION_JSON);
        assertThat(JSON.readTree(result.getResponse().getContentAsByteArray())).isEqualTo(
                JSON.readTree("{\"runs\":[" + run("split", "7211B", 1, "validation", "tmin") + "]}"));
    }

    @Test
    void listsAnEmptyArrayForValidationWhenTheIndexOnlyDeclaresTest() throws IOException {
        Files.writeString(root.resolve("runs.json"),
                "{\"runs\":[" + run("demo-1", "7211B", 1, "test", "tmin") + "]}");
        var result = mvc.get().uri(RUNS + VALIDATION_QUERY).exchange();
        assertThat(result).hasStatusOk().hasContentType(MediaType.APPLICATION_JSON);
        assertThat(JSON.readTree(result.getResponse().getContentAsByteArray())).isEqualTo(JSON.readTree("{\"runs\":[]}"));
    }

    @ParameterizedTest
    @ValueSource(strings = { "predictions", "evaluation" })
    void servesTheExportBytesUnchanged(String operation) {
        var result = mvc.get().uri(RUN + "/" + operation + QUERY).exchange();
        assertThat(result).hasStatusOk().hasContentType(MediaType.APPLICATION_JSON);
        assertThat(result.getResponse().getContentAsByteArray()).isEqualTo(
                (operation.equals("predictions") ? PREDICTIONS : EVALUATION).getBytes(StandardCharsets.UTF_8));
    }

    static Stream<Arguments> invalidContexts() {
        var valid = Map.of("stationId", "7211B", "horizonDays", "1", "split", "test", "variable", "tmin");
        var invalid = Map.of("stationId", "other", "horizonDays", "2", "split", "train", "variable", "mean");
        return Stream.of(RUNS, RUN + "/predictions", RUN + "/evaluation").flatMap(path -> Stream.concat(
                valid.keySet().stream().flatMap(name -> Stream.of(
                        Arguments.of(path, QUERY.replace(name + "=" + valid.get(name), name + "Omitted=1")),
                        Arguments.of(path, QUERY.replace(name + "=" + valid.get(name), name + "=" + invalid.get(name))))),
                Stream.of(Arguments.of(path, QUERY.replace("horizonDays=1", "horizonDays=1.5")))));
    }

    @ParameterizedTest
    @MethodSource("invalidContexts")
    void rejectsMissingOrInvalidContext(String path, String query) {
        assertProblem(mvc.get().uri(path + query).exchange(), 400);
    }

    @ParameterizedTest
    @ValueSource(strings = { "Demo-1", "..", "demo/1", "%2e%2e", "demo%2F1", "demo-1;x=1" })
    void rejectsInvalidRunIdentifiersBeforeReading(String runId) {
        assertProblem(mvc.get().uri(URI.create(RUNS + "/" + runId + "/predictions" + QUERY)).exchange(), 400);
    }

    @ParameterizedTest
    @ValueSource(strings = { "predictions", "evaluation" })
    void returnsNotFoundForUnknownRuns(String operation) {
        assertProblem(mvc.get().uri(RUNS + "/unknown/" + operation + QUERY).exchange(), 404);
    }

    @ParameterizedTest
    @ValueSource(strings = { "predictions", "evaluation" })
    void servesTheValidationExportBytesUnchanged(String operation) {
        var result = mvc.get().uri(RUNS + "/split/" + operation + VALIDATION_QUERY).exchange();
        assertThat(result).hasStatusOk().hasContentType(MediaType.APPLICATION_JSON);
        assertThat(result.getResponse().getContentAsByteArray()).isEqualTo(
                validationPayload(operation.equals("predictions") ? PREDICTIONS : EVALUATION)
                        .getBytes(StandardCharsets.UTF_8));
    }

    @ParameterizedTest
    @ValueSource(strings = { "predictions", "evaluation" })
    void reportsMissingExportsForKnownRunsInBothSplits(String operation) throws IOException {
        Files.delete(root.resolve("split/validation/tmin/" + operation + ".json"));
        Files.delete(root.resolve("demo-1/test/tmin/" + operation + ".json"));
        assertProblem(mvc.get().uri(RUNS + "/split/" + operation + VALIDATION_QUERY).exchange(), 404);
        assertProblem(mvc.get().uri(RUN + "/" + operation + QUERY).exchange(), 404);
    }

    @ParameterizedTest
    @ValueSource(strings = { "\"demo-1\"", "\"7211B\"", ":1", "\"test\"", "\"tmin\"" })
    void rejectsAnExportWhoseContextDoesNotMatch(String token) throws IOException {
        Files.writeString(predictionsFile(), PREDICTIONS.replace(token, token.equals(":1") ? ":2" : "\"other\""));
        assertProblem(mvc.get().uri(RUN + "/predictions" + QUERY).exchange(), 500);
    }

    @Test
    void rejectsAValidationExportWithTestInItsContext() throws IOException {
        Path file = root.resolve("split/validation/tmin/predictions.json");
        Files.writeString(file, validationPayload(PREDICTIONS).replace("\"split\":\"validation\"", "\"split\":\"test\""));
        assertProblem(mvc.get().uri(RUNS + "/split/predictions" + VALIDATION_QUERY).exchange(), 500);
    }

    @Test
    void reportsAnUnreadableExportWithoutLeakingPaths() throws IOException {
        Files.delete(predictionsFile());
        Files.createDirectory(predictionsFile());
        try {
            assertProblem(mvc.get().uri(RUN + "/predictions" + QUERY).exchange(), 500);
        } finally {
            Files.delete(predictionsFile());
        }
    }

    @Test
    void reportsAMissingIndexAsAnInternalError() throws IOException {
        Files.delete(root.resolve("runs.json"));
        assertProblem(mvc.get().uri(RUNS + QUERY).exchange(), 500);
        assertProblem(mvc.get().uri(RUN + "/predictions" + QUERY).exchange(), 500);
    }

    @Test
    void reportsMalformedJsonWithoutLeakingItsContent() throws IOException {
        Files.writeString(predictionsFile(), "private-fixture-content");
        var result = mvc.get().uri(RUN + "/predictions" + QUERY).exchange();
        assertProblem(result, 500);
        assertThat(result.getResponse().getContentAsByteArray()).asString(StandardCharsets.UTF_8)
                .doesNotContain("private-fixture-content", root.toString(), "Exception");
    }

    @ParameterizedTest
    @ValueSource(strings = { "/api/v1/unknown", "/error" })
    void formatsUnknownRoutesAsProblems(String path) {
        assertProblem(mvc.get().uri(path + QUERY).accept(MediaType.TEXT_HTML).exchange(), 404);
    }

    @ParameterizedTest
    @ValueSource(strings = { "POST", "PUT", "PATCH", "DELETE", "OPTIONS" })
    void disallowsNonGetMethods(String method) {
        assertProblem(mvc.method(HttpMethod.valueOf(method)).uri(RUNS + QUERY).exchange(), 405);
    }

    @Test
    void disallowsHeadWithoutReturningTheResource() {
        assertThat(mvc.head().uri(RUNS + QUERY).exchange()).hasStatus(405)
                .hasContentType(MediaType.APPLICATION_PROBLEM_JSON);
    }

    @Test
    void allowsGetAndItsPreflightFromConfiguredOrigin() {
        assertThat(mvc.get().uri(RUNS + QUERY).header(HttpHeaders.ORIGIN, ORIGIN).exchange())
                .hasStatusOk().hasHeader(HttpHeaders.ACCESS_CONTROL_ALLOW_ORIGIN, ORIGIN);
        assertThat(mvc.options().uri(RUNS).header(HttpHeaders.ORIGIN, ORIGIN)
                .header(HttpHeaders.ACCESS_CONTROL_REQUEST_METHOD, "GET").exchange())
                .hasStatusOk().hasHeader(HttpHeaders.ACCESS_CONTROL_ALLOW_ORIGIN, ORIGIN)
                .hasHeader(HttpHeaders.ACCESS_CONTROL_ALLOW_METHODS, "GET");
    }

    @Test
    void deniesUnconfiguredOriginsAndPreflightsForOtherMethods() {
        var denied = mvc.get().uri(RUNS + QUERY).header(HttpHeaders.ORIGIN, "http://untrusted.example").exchange();
        assertProblem(denied, 403);
        assertThat(denied.getResponse().getHeader(HttpHeaders.ACCESS_CONTROL_ALLOW_ORIGIN)).isNull();
        assertProblem(mvc.options().uri(RUNS).header(HttpHeaders.ORIGIN, ORIGIN)
                .header(HttpHeaders.ACCESS_CONTROL_REQUEST_METHOD, "POST").exchange(), 403);
    }

    @Test
    void returnsNotFoundForPreflightToAnUnknownRoute() {
        assertProblem(mvc.options().uri("/api/v1/unknown").header(HttpHeaders.ORIGIN, ORIGIN)
                .header(HttpHeaders.ACCESS_CONTROL_REQUEST_METHOD, "GET").exchange(), 404);
    }

    static void assertProblem(MvcTestResult result, int status) {
        assertThat(result).hasStatus(status).hasContentType(MediaType.APPLICATION_PROBLEM_JSON);
        var problem = JSON.readTree(result.getResponse().getContentAsByteArray());
        assertThat(problem.size()).isEqualTo(3);
        assertThat(problem.path("status").intValue()).isEqualTo(status);
        assertThat(problem.path("title").stringValue()).isNotBlank();
        assertThat(problem.path("detail").stringValue()).isNotBlank();
    }

    private static String run(String id, String station, int horizon, String split, String variable) {
        return RUN_JSON.formatted(id, station, horizon, split, variable);
    }

    private static Path predictionsFile() {
        return root.resolve("demo-1/test/tmin/predictions.json");
    }

    private static String validationPayload(String payload) {
        return payload.replace("\"split\":\"test\"", "\"split\":\"validation\"").replace("\"demo-1\"", "\"split\"")
                .replace("2024-01-01", "2022-01-01").replace("2025-12-31", "2023-12-31");
    }
}
