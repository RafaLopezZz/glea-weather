package com.glea.weather.viewer;

import static com.glea.weather.viewer.ViewerControllerTest.assertProblem;
import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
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
class ViewerEstimatesTest {

    private static final String HISTORY = "/api/v1/estimates";
    private static final String LATEST = HISTORY + "/latest";
    private static final String ORIGIN = "http://viewer.example:4200";
    private static final String DENIED_ORIGIN = "http://untrusted.example";
    private static final String QUERY = "?stationId=7211B&horizonDays=1&variable=tmin";
    private static final String ESTIMATE = """
            {
              "context": {"stationId":"7211B","horizonDays":1,"variable":"tmin"},
              "estimateId":"demo","acquisitionRunId":"acquisition","trainingRunId":"training",
              "issuedAt":"2026-12-08T12:00:00Z","dataCutoff":"2026-12-04",
              "targetDate":"2026-12-06","expectedPublication":"2026-12-10",
              "leadDays":2,"targetRole":null,"referenceModel":"Ridge-M1",
              "inputs":[{"date":"2026-11-28","observedC":2},{"date":"2026-11-29","observedC":3},
                        {"date":"2026-11-30","observedC":4},{"date":"2026-12-01","observedC":5},
                        {"date":"2026-12-02","observedC":6},{"date":"2026-12-03","observedC":7},
                        {"date":"2026-12-04","observedC":8}],
              "predictions":[{"model":"M0","family":null,"predictedC":8,"typicalErrorC":2,"extremeWarning":false,
                              "modelSha256":null}],
              "verification":null
            }
            """;
    private static final JsonMapper JSON = JsonMapper.builder().build();
    private static final String ATTEMPT = """
            {"attemptedAt":"2026-12-08T13:00:00Z",
             "reason":{"code":"missing_input","date":"2026-12-04","variable":"tmax"},
             "message":"Missing input."}
            """;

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
        for (String variable : new String[] { "tmin", "tmax" }) {
            Path directory = Files.createDirectories(root.resolve("estimates").resolve(variable));
            String estimate = ESTIMATE.replace("\"tmin\"", "\"" + variable + "\"");
            Files.writeString(directory.resolve("latest.json"), estimate);
            Files.writeString(directory.resolve("history.json"), history(estimate, "null"));
        }
    }

    static Stream<Arguments> exports() {
        return Stream.of("tmin", "tmax").flatMap(variable -> {
            String estimate = ESTIMATE.replace("\"tmin\"", "\"" + variable + "\"");
            return Stream.of(Arguments.of(LATEST, variable, estimate),
                    Arguments.of(HISTORY, variable, history(estimate, "null")));
        });
    }

    @ParameterizedTest
    @MethodSource("exports")
    void servesExactExportBytes(String path, String variable, String payload) {
        assertBytes(path, QUERY.replace("tmin", variable), payload);
    }

    static Stream<String> attempts() {
        return Stream.concat(Stream.of("null", ATTEMPT),
                Stream.of("no_published_data", "lead_not_supported", "already_observed").map(code -> """
                        {"attemptedAt":"2026-12-08T13:00:00Z",
                         "reason":{"code":"%s","date":null,"variable":null},
                         "message":"Not issued."}
                        """.formatted(code)));
    }

    @ParameterizedTest
    @MethodSource("attempts")
    void servesEmptyHistoryWithOrWithoutAnAttempt(String attempt) throws IOException {
        Files.delete(fileFor(LATEST));
        String payload = history("", attempt);
        Files.writeString(fileFor(HISTORY), payload);
        assertBytes(HISTORY, QUERY, payload);
    }

    static Stream<Arguments> invalidQueries() {
        var values = Map.of("stationId=7211B", "stationId=other", "horizonDays=1", "horizonDays=2",
                "variable=tmin", "variable=mean");
        return Stream.of(LATEST, HISTORY).flatMap(path -> Stream.concat(
                values.entrySet().stream().flatMap(pair -> Stream.of(
                        Arguments.of(path, QUERY.replace(pair.getKey(), "unrelated=1")),
                        Arguments.of(path, QUERY.replace(pair.getKey(), pair.getValue())),
                        Arguments.of(path, QUERY + "&" + pair.getKey()))),
                Stream.of(Arguments.of(path, QUERY.replace("horizonDays=1", "horizonDays=1.5")))));
    }

    @ParameterizedTest
    @MethodSource("invalidQueries")
    void rejectsMissingInvalidAndRepeatedParameters(String path, String query) {
        assertProblem(mvc.get().uri(path + query).exchange(), 400);
    }

    @ParameterizedTest
    @ValueSource(strings = { LATEST, HISTORY })
    void reportsMissingExportAsNotFound(String path) throws IOException {
        Files.delete(fileFor(path));
        var result = mvc.get().uri(path + QUERY).exchange();
        assertProblem(result, 404);
        assertThat(result.getResponse().getContentAsString())
                .contains("The requested resource is not available.");
    }

    static Stream<Arguments> mismatchedExports() {
        return Stream.of(ESTIMATE.replace("\"tmin\"", "\"tmax\""),
                ESTIMATE.replace("\"7211B\"", "\"other\""), ESTIMATE.replace("\"horizonDays\":1", "\"horizonDays\":2"))
                .flatMap(estimate -> Stream.of(Arguments.of(LATEST, estimate),
                        Arguments.of(HISTORY, history(ESTIMATE + "," + estimate, "null"))));
    }

    static Stream<String> estimatesOutsideTheContract() {
        return Stream.of(ESTIMATE.replace("\"leadDays\":2", "\"leadDays\":1"),
                ESTIMATE.replace("\"leadDays\":2", "\"leadDays\":6"),
                ESTIMATE.replace("\"leadDays\":2", "\"leadDays\":\"2\""),
                ESTIMATE.replace("\"targetRole\":null", "\"targetRole\":\"yesterday\""),
                ESTIMATE.replace("\"referenceModel\":\"Ridge-M1\"", "\"referenceModel\":\"HGB-M1\""),
                ESTIMATE.replace("\"leadDays\":2,", ""),
                ESTIMATE.replace("\"targetRole\":null,", "\"targetRole\":null,\"extra\":1,"));
    }

    @ParameterizedTest
    @MethodSource("estimatesOutsideTheContract")
    void rejectsEstimatesOutsideContract120(String estimate) throws IOException {
        Files.writeString(fileFor(LATEST), estimate);
        Files.writeString(fileFor(HISTORY), history(estimate, "null"));
        assertProblem(mvc.get().uri(LATEST + QUERY).exchange(), 500);
        assertProblem(mvc.get().uri(HISTORY + QUERY).exchange(), 500);
    }

    @ParameterizedTest
    @ValueSource(strings = { "unknown_code", "" })
    void rejectsAnAttemptWithAnUnknownCode(String code) throws IOException {
        Files.writeString(fileFor(HISTORY), history(ESTIMATE, ATTEMPT.replace("missing_input", code)));
        assertProblem(mvc.get().uri(HISTORY + QUERY).exchange(), 500);
    }

    @Test
    void fixturesFollowContract120() throws IOException {
        var contract = ContractSchema.load(ViewerExportsContractTest.OPENAPI);
        assertThat(contract.errors("/components/schemas/Estimate", JSON.readTree(ESTIMATE))).isEmpty();
        attempts().forEach(attempt -> assertThat(contract.errors("/components/schemas/Estimates",
                JSON.readTree(history(ESTIMATE, attempt)))).isEmpty());
    }

    static Stream<Arguments> malformedExports() {
        String contextOnly = "{\"context\":{\"stationId\":\"7211B\",\"horizonDays\":1,\"variable\":\"tmin\"}}";
        return Stream.concat(
                Stream.of("[]", "not-json", "{}", contextOnly, ESTIMATE + "{}",
                        ESTIMATE.replace("\"variable\":\"tmin\"", "\"variable\":\"tmax\",\"variable\":\"tmin\""))
                        .map(payload -> Arguments.of(LATEST, payload)),
                Stream.of("[]", "not-json", "{\"estimates\":[]}", "{\"estimates\":{},\"lastAttempt\":null}",
                        history("null", "null"), history(contextOnly, "null"), history("", "false"), history("", "{}"))
                        .map(payload -> Arguments.of(HISTORY, payload)));
    }

    @ParameterizedTest
    @MethodSource({ "mismatchedExports", "malformedExports" })
    void reportsInvalidExportAsInternalError(String path, String payload) throws IOException {
        Files.writeString(fileFor(path), payload);
        assertProblem(mvc.get().uri(path + QUERY).exchange(), 500);
    }

    @ParameterizedTest
    @ValueSource(strings = { LATEST, HISTORY })
    void appliesCorsToGetAndPreflight(String path) {
        assertThat(mvc.get().uri(path + QUERY).header(HttpHeaders.ORIGIN, ORIGIN).exchange())
                .hasStatusOk().hasHeader(HttpHeaders.ACCESS_CONTROL_ALLOW_ORIGIN, ORIGIN);
        assertThat(preflight(path, ORIGIN))
                .hasStatusOk().hasHeader(HttpHeaders.ACCESS_CONTROL_ALLOW_ORIGIN, ORIGIN)
                .hasHeader(HttpHeaders.ACCESS_CONTROL_ALLOW_METHODS, "GET");
        assertProblem(mvc.get().uri(path + QUERY).header(HttpHeaders.ORIGIN, DENIED_ORIGIN).exchange(), 403);
        assertProblem(preflight(path, DENIED_ORIGIN), 403);
    }

    @ParameterizedTest
    @ValueSource(strings = { LATEST, HISTORY })
    void rejectsPostAndHeadWithAllowGet(String path) {
        var post = mvc.post().uri(path + QUERY).exchange();
        assertProblem(post, 405);
        assertThat(post).hasHeader(HttpHeaders.ALLOW, "GET");
        assertThat(mvc.head().uri(path + QUERY).exchange()).hasStatus(405).hasHeader(HttpHeaders.ALLOW, "GET");
    }

    @ParameterizedTest
    @ValueSource(strings = { HISTORY + "/unknown", LATEST + "/", LATEST + ";ignored=1" })
    void rejectsUnknownGetAndPreflightRoutes(String path) {
        assertProblem(mvc.get().uri(path + QUERY).exchange(), 404);
        assertProblem(preflight(path, ORIGIN), 404);
    }

    private MvcTestResult preflight(String path, String origin) {
        return mvc.options().uri(path).header(HttpHeaders.ORIGIN, origin)
                .header(HttpHeaders.ACCESS_CONTROL_REQUEST_METHOD, "GET").exchange();
    }

    private void assertBytes(String path, String query, String payload) {
        var result = mvc.get().uri(path + query).exchange();
        assertThat(result).hasStatusOk().hasContentType(MediaType.APPLICATION_JSON);
        assertThat(result.getResponse().getContentAsByteArray()).isEqualTo(payload.getBytes(StandardCharsets.UTF_8));
    }

    private static String history(String estimates, String attempt) {
        return "{ \"estimates\": [" + estimates + "], \"lastAttempt\": " + attempt + " }\n";
    }

    private static Path fileFor(String path) {
        return root.resolve("estimates/tmin").resolve(path.equals(LATEST) ? "latest.json" : "history.json");
    }
}
