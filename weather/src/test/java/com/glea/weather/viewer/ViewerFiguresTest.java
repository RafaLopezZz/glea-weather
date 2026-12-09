package com.glea.weather.viewer;

import static com.glea.weather.viewer.ViewerControllerTest.assertProblem;
import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import java.io.IOException;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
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

@WebMvcTest
@TestPropertySource(properties = {
        "spring.main.web-application-type=servlet",
        "glea.viewer-origins=http://viewer.example:4200"
})
class ViewerFiguresTest {

    private static final String FIGURES = "/api/v1/figures";
    private static final String ORIGIN = "http://viewer.example:4200";
    private static final String SVG = "<svg xmlns=\"http://www.w3.org/2000/svg\"><script>alert(1)</script></svg>\r\n";
    private static final byte[] PNG = { (byte) 0x89, 'P', 'N', 'G', '\r', '\n', 0x1a, '\n', 0, 1, 2 };
    private static final String SECRET = "outside-the-figures-root";
    private static final String ENTRY = """
            {"id":"%1$s","order":%2$d,"section":"Datos","title":"Title","subtitle":"Subtitle","caption":"Caption",
             "files":{"svg":"%1$s.svg","png":"%1$s.png"},"sha256":{"svg":"%3$s","png":"%4$s"}}""";

    @TempDir
    static Path base;

    @Autowired
    MockMvcTester mvc;

    @DynamicPropertySource
    static void roots(DynamicPropertyRegistry registry) {
        registry.add("glea.viewer-root", () -> base.resolve("viewer").toString());
        registry.add("glea.figures-root", () -> base.resolve("story").toString());
    }

    @BeforeEach
    void exportFixtures() throws IOException {
        Path story = Files.createDirectories(base.resolve("story"));
        Files.createDirectories(base.resolve("viewer"));
        Files.writeString(base.resolve("secret.svg"), SECRET);
        Files.writeString(base.resolve("viewer/runs.json"), SECRET);
        Files.writeString(story.resolve("F1.svg"), SVG);
        Files.write(story.resolve("F1.png"), PNG);
        Files.deleteIfExists(story.resolve("F2.svg"));
        Files.deleteIfExists(story.resolve("F2.png"));
        // F9 existe en disco, pero no en el índice.
        Files.writeString(story.resolve("F9.svg"), SVG);
        Files.writeString(story.resolve("index.json"), index(
                ENTRY.formatted("F1", 1, sha256(SVG.getBytes(StandardCharsets.UTF_8)), sha256(PNG)),
                ENTRY.formatted("F2", 2, "0".repeat(64), "0".repeat(64))));
    }

    @Test
    void servesTheIndexBytesUnchanged() throws IOException {
        var result = mvc.get().uri(FIGURES).exchange();
        assertThat(result).hasStatusOk().hasContentType(MediaType.APPLICATION_JSON);
        assertThat(result.getResponse().getContentAsByteArray())
                .isEqualTo(Files.readAllBytes(base.resolve("story/index.json")));
    }

    @Test
    void servesSvgWithItsTypeNosniffAndAPolicyThatBlocksScripts() throws IOException {
        var result = mvc.get().uri(FIGURES + "/F1.svg").exchange();
        assertThat(ContractSchema.load(ViewerExportsContractTest.OPENAPI).responseErrors("/figures/{file}", result))
                .isEmpty();
        assertThat(result).hasStatusOk().hasContentType("image/svg+xml")
                .hasHeader("X-Content-Type-Options", "nosniff");
        String policy = result.getResponse().getHeader("Content-Security-Policy");
        assertThat(policy).contains("default-src 'none'", "sandbox").doesNotContain("script-src", "unsafe-eval");
        assertThat(result.getResponse().getContentAsByteArray()).isEqualTo(SVG.getBytes(StandardCharsets.UTF_8));
    }

    @Test
    void servesPngWithItsTypeAndNosniff() throws IOException {
        var result = mvc.get().uri(FIGURES + "/F1.png").exchange();
        assertThat(ContractSchema.load(ViewerExportsContractTest.OPENAPI).responseErrors("/figures/{file}", result))
                .isEmpty();
        assertThat(result).hasStatusOk().hasContentType(MediaType.IMAGE_PNG)
                .hasHeader("X-Content-Type-Options", "nosniff");
        assertThat(result.getResponse().getHeader("Content-Security-Policy")).isNull();
        assertThat(result.getResponse().getContentAsByteArray()).isEqualTo(PNG);
    }

    @ParameterizedTest
    @ValueSource(strings = { "F9.svg", "F3.png", "index.json", "F1.gif", "F1", "f1.svg", "F01.svg", "secret.svg" })
    void returnsNotFoundForNamesOutsideTheIndex(String name) throws IOException {
        assertNotServed(mvc.get().uri(FIGURES + "/" + name).exchange(), 404);
    }

    @ParameterizedTest
    @ValueSource(strings = { "F2.svg", "F2.png" })
    void returnsNotFoundForAnIndexedFigureWithoutItsFile(String name) {
        assertProblem(mvc.get().uri(FIGURES + "/" + name).exchange(), 404);
    }

    @ParameterizedTest
    @ValueSource(strings = { "..%2Fsecret.svg", "%2e%2e%2fsecret.svg", "%2E%2E%2F%2E%2E%2Fsecret.svg",
            "..%5Csecret.svg", "%2e%2e%5csecret.svg", "F1.svg%2F..%2F..%2Fsecret.svg", "..%2Fviewer%2Fruns.json",
            "%2e%2e", "F1.svg%00", "F1..svg" })
    void rejectsEncodedTraversalAndBackslashesBeforeReading(String name) throws IOException {
        assertNotServed(mvc.get().uri(URI.create(FIGURES + "/" + name)).exchange(), 400);
    }

    @ParameterizedTest
    @ValueSource(strings = { "/../secret.svg", "/../viewer/runs.json", "/./F1.svg/../../secret.svg" })
    void neverServesFilesReachedWithDotSegments(String suffix) {
        var result = mvc.get().uri(URI.create(FIGURES + suffix)).exchange();
        assertThat(result.getResponse().getStatus()).isIn(400, 404);
        assertThat(result.getResponse().getContentAsByteArray()).asString(StandardCharsets.UTF_8)
                .doesNotContain(SECRET);
    }

    @Test
    void doesNotFollowALinkOutsideTheRoot() throws IOException {
        Path link = base.resolve("story/F3.svg");
        Files.deleteIfExists(link);
        try {
            Files.createSymbolicLink(link, base.resolve("secret.svg"));
        } catch (IOException | UnsupportedOperationException e) {
            assumeTrue(false, "Symbolic links are not available: " + e.getMessage());
        }
        Files.writeString(base.resolve("story/index.json"), index(
                ENTRY.formatted("F3", 1, sha256(SECRET.getBytes(StandardCharsets.UTF_8)), "0".repeat(64))));
        assertNotServed(mvc.get().uri(FIGURES + "/F3.svg").exchange(), 404);
    }

    @Test
    void reportsAFigureThatDoesNotMatchItsHashAsAnInternalError() throws IOException {
        Files.writeString(base.resolve("story/F1.svg"), SVG.replace("alert", "other"));
        assertProblem(mvc.get().uri(FIGURES + "/F1.svg").exchange(), 500);
    }

    @ParameterizedTest
    @ValueSource(strings = { "{\"files\":\"F1.svg\"}", "{\"version\":1,\"figures\":[{\"id\":\"../x\"}]}", "[]",
            "not-json" })
    void reportsAnInvalidIndexAsAnInternalError(String index) throws IOException {
        Files.writeString(base.resolve("story/index.json"), index);
        assertProblem(mvc.get().uri(FIGURES).exchange(), 500);
        assertProblem(mvc.get().uri(FIGURES + "/F1.svg").exchange(), 500);
    }

    @Test
    void takesTheFileNameFromTheIndexAndRejectsAMismatch() throws IOException {
        Files.writeString(base.resolve("story/index.json"), index(ENTRY.formatted("F1", 1, "0".repeat(64), "0".repeat(64))
                .replace("\"svg\":\"F1.svg\"", "\"svg\":\"../secret.svg\"")));
        assertNotServed(mvc.get().uri(FIGURES + "/F1.svg").exchange(), 500);
    }

    @Test
    void reportsAMissingIndexAsNotFound() throws IOException {
        Files.delete(base.resolve("story/index.json"));
        assertProblem(mvc.get().uri(FIGURES).exchange(), 404);
        assertProblem(mvc.get().uri(FIGURES + "/F1.svg").exchange(), 404);
    }

    @ParameterizedTest
    @ValueSource(strings = { FIGURES, FIGURES + "/F1.svg", FIGURES + "/F1.png" })
    void appliesCorsToGetAndPreflight(String path) {
        assertThat(mvc.get().uri(path).header(HttpHeaders.ORIGIN, ORIGIN).exchange())
                .hasStatusOk().hasHeader(HttpHeaders.ACCESS_CONTROL_ALLOW_ORIGIN, ORIGIN);
        assertThat(mvc.options().uri(path).header(HttpHeaders.ORIGIN, ORIGIN)
                .header(HttpHeaders.ACCESS_CONTROL_REQUEST_METHOD, "GET").exchange())
                .hasStatusOk().hasHeader(HttpHeaders.ACCESS_CONTROL_ALLOW_METHODS, "GET");
        assertProblem(mvc.get().uri(path).header(HttpHeaders.ORIGIN, "http://untrusted.example").exchange(), 403);
    }

    @ParameterizedTest
    @ValueSource(strings = { FIGURES, FIGURES + "/F1.svg" })
    void rejectsPostWithAllowGet(String path) {
        var post = mvc.post().uri(path).exchange();
        assertProblem(post, 405);
        assertThat(post).hasHeader(HttpHeaders.ALLOW, "GET");
    }

    @ParameterizedTest
    @ValueSource(strings = { FIGURES + ";x=1", FIGURES + "/F1.svg/extra", FIGURES + "/" })
    void rejectsOtherFigureRoutes(String path) {
        assertThat(mvc.get().uri(URI.create(path)).exchange().getResponse().getStatus()).isIn(400, 404);
    }

    private static void assertNotServed(MvcTestResult result, int status) throws IOException {
        assertProblem(result, status);
        assertThat(ContractSchema.load(ViewerExportsContractTest.OPENAPI).responseErrors("/figures/{file}", result))
                .isEmpty();
        assertThat(result.getResponse().getContentAsByteArray()).asString(StandardCharsets.UTF_8)
                .doesNotContain(SECRET, "<svg", base.toString());
    }

    private static String index(String... entries) {
        return "{\"version\":1,\"figures\":[" + String.join(",", entries) + "]}\n";
    }

    static String sha256(byte[] bytes) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }
}
