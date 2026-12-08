package com.glea.weather;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;

import javax.sql.DataSource;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.config.BeanPostProcessor;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.context.event.ApplicationEnvironmentPreparedEvent;
import org.springframework.boot.context.event.ApplicationStartedEvent;
import org.springframework.boot.web.server.context.WebServerApplicationContext;
import org.springframework.context.ApplicationListener;
import org.springframework.core.env.MapPropertySource;
import org.springframework.jdbc.datasource.DelegatingDataSource;
import org.springframework.web.client.RestClient;

import tools.jackson.databind.json.JsonMapper;

class WeatherApplicationModeTest {

    @TempDir
    Path viewerRoot;

    @Test
    void noArgumentsStartWithoutAWebServer() {
        var application = offlineApplication();
        try (var context = application.run()) {
            assertThat(application.getWebApplicationType()).isEqualTo(WebApplicationType.NONE);
            assertThat(context).isNotInstanceOf(WebServerApplicationContext.class);
        }
    }

    @Test
    void serveStartsTheWebServerWithoutUsingJdbcOrAemet() throws Exception {
        Files.writeString(viewerRoot.resolve("runs.json"), "{\"runs\":[]}");
        var application = offlineApplication("--serve");
        try (var context = application.run("--serve"); var client = HttpClient.newHttpClient()) {
            assertThat(application.getWebApplicationType()).isEqualTo(WebApplicationType.SERVLET);
            assertThat(context).isInstanceOf(WebServerApplicationContext.class);
            int port = ((WebServerApplicationContext) context).getWebServer().getPort();
            var runs = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port
                    + "/api/v1/runs?stationId=7211B&horizonDays=1&split=test&variable=tmin")).build();
            assertThat(client.send(runs, HttpResponse.BodyHandlers.ofString()).body()).isEqualTo("{\"runs\":[]}");
            for (String id : new String[] { "..", "%2e%2e", "demo%2F1" }) {
                var request = HttpRequest.newBuilder(URI.create(
                        "http://127.0.0.1:" + port + "/api/v1/runs/" + id + "/predictions")).build();
                var response = client.send(request, HttpResponse.BodyHandlers.ofString());
                assertThat(response.statusCode()).as("runId %s", id).isEqualTo(400);
                assertThat(response.headers().firstValue("Content-Type")).as("runId %s", id)
                        .contains("application/problem+json");
                var problem = JsonMapper.builder().build().readTree(response.body());
                assertThat(problem.size()).isEqualTo(3);
                assertThat(problem.path("status").intValue()).isEqualTo(400);
                assertThat(problem.path("title").stringValue()).isNotBlank();
                assertThat(problem.path("detail").stringValue()).isNotBlank();
            }
        }
    }

    @ParameterizedTest
    @ValueSource(strings = { "--serve", "--serve=true" })
    void serveWithOtherArgumentsFailsWithoutStartingAWebServer(String serve) {
        String[] args = { serve, "--extra" };
        var application = offlineApplication(args);
        var started = new AtomicBoolean();
        application.addListeners((ApplicationListener<ApplicationStartedEvent>) event -> {
            started.set(true);
            assertThat(event.getApplicationContext()).isNotInstanceOf(WebServerApplicationContext.class);
        });

        assertThatThrownBy(() -> application.run(args)).isInstanceOf(IllegalArgumentException.class)
                .hasMessage("Invalid command options.");
        assertThat(started).isTrue();
        assertThat(application.getWebApplicationType()).isEqualTo(WebApplicationType.NONE);
    }

    private SpringApplication offlineApplication(String... args) {
        var application = WeatherApplication.createApplication(args);
        application.addListeners((ApplicationListener<ApplicationEnvironmentPreparedEvent>) event ->
                event.getEnvironment().getPropertySources().addFirst(new MapPropertySource("offlineTest", Map.of(
                        "spring.datasource.url", "jdbc:no-real-driver:offline",
                        "spring.datasource.username", "offline-user",
                        "spring.datasource.password", "offline-placeholder",
                        "glea.viewer-root", viewerRoot.toString(),
                        "server.address", "127.0.0.1",
                        "server.port", "0"))));
        application.addInitializers(context -> context.addBeanFactoryPostProcessor(factory ->
                factory.addBeanPostProcessor(new BeanPostProcessor() {
                    @Override
                    public Object postProcessAfterInitialization(Object bean, String beanName) {
                        if (bean instanceof DataSource dataSource) {
                            return new DelegatingDataSource(dataSource) {
                                @Override
                                public Connection getConnection() {
                                    throw new AssertionError("Startup must not connect to the database.");
                                }

                                @Override
                                public Connection getConnection(String username, String password) {
                                    return getConnection();
                                }
                            };
                        }
                        if (bean instanceof RestClient.Builder builder) {
                            builder.requestInterceptor((request, body, execution) -> {
                                throw new AssertionError("Startup must not send requests to AEMET.");
                            });
                        }
                        return bean;
                    }
                })));
        return application;
    }
}
