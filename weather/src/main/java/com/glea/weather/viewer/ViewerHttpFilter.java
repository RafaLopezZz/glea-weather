package com.glea.weather.viewer;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;
import java.util.regex.Pattern;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.server.ServerHttpResponse;
import org.springframework.stereotype.Component;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.CorsUtils;
import org.springframework.web.cors.DefaultCorsProcessor;
import org.springframework.web.filter.OncePerRequestFilter;
import org.springframework.web.util.UriUtils;

import tools.jackson.databind.json.JsonMapper;

/** Comprueba las restricciones HTTP antes de que el enrutador interprete la ruta. */
@Component
@ConditionalOnWebApplication(type = ConditionalOnWebApplication.Type.SERVLET)
class ViewerHttpFilter extends OncePerRequestFilter {

    private static final Pattern EXPORT_PATH = Pattern.compile("/api/v1/runs/(.*)/(?:predictions|evaluation)");
    private static final String ESTIMATES_PATH = "/api/v1/estimates";
    private static final String FIGURES_PATH = "/api/v1/figures";
    // Nombre de fichero sin separadores ni «..»; el controlador solo sirve los que figuran en el índice.
    private static final Pattern FIGURE_NAME = Pattern.compile("[A-Za-z0-9_-]{1,64}(?:\\.[A-Za-z0-9]{1,8})?");

    private final JsonMapper json;
    private final CorsConfiguration cors = new CorsConfiguration();
    private final DefaultCorsProcessor corsProcessor = new DefaultCorsProcessor() {
        @Override
        protected void rejectRequest(ServerHttpResponse response) throws IOException {
            response.setStatusCode(HttpStatus.FORBIDDEN);
            response.getHeaders().setContentType(MediaType.APPLICATION_PROBLEM_JSON);
            response.getBody().write(json.writeValueAsBytes(ViewerErrors.problem(HttpStatus.FORBIDDEN)));
            response.flush();
        }
    };

    ViewerHttpFilter(@Value("${glea.viewer-origins}") String origins, JsonMapper json) {
        this.json = json;
        cors.setAllowedOrigins(Arrays.stream(origins.split(",")).map(String::trim)
                .filter(origin -> !origin.isEmpty() && !"*".equals(origin)).toList());
        cors.setAllowedMethods(List.of("GET"));
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        boolean preflight = CorsUtils.isPreFlightRequest(request);
        if (!"GET".equals(request.getMethod()) && !preflight) {
            response.setHeader(HttpHeaders.ALLOW, "GET");
            writeProblem(response, HttpStatus.METHOD_NOT_ALLOWED);
            return;
        }
        if (!corsProcessor.processRequest(cors, request, response)) {
            return;
        }
        String path;
        try {
            path = UriUtils.decode(request.getRequestURI().substring(request.getContextPath().length()),
                    StandardCharsets.UTF_8);
        } catch (IllegalArgumentException exception) {
            writeProblem(response, HttpStatus.BAD_REQUEST);
            return;
        }
        // Comprueba el identificador original, incluso cuando contiene una barra codificada.
        var export = EXPORT_PATH.matcher(path);
        boolean exportRoute = export.matches();
        boolean estimateRoute = ESTIMATES_PATH.equals(path) || (ESTIMATES_PATH + "/latest").equals(path);
        boolean figureFile = path.startsWith(FIGURES_PATH + "/");
        boolean figureRoute = FIGURES_PATH.equals(path) || figureFile;
        if ((exportRoute && !ViewerController.RUN_ID.matcher(export.group(1)).matches())
                || (figureFile && !FIGURE_NAME.matcher(path.substring(FIGURES_PATH.length() + 1)).matches())) {
            writeProblem(response, HttpStatus.BAD_REQUEST);
        } else if (!estimateRoute && (path.startsWith(ESTIMATES_PATH + "/")
                || path.startsWith(ESTIMATES_PATH + ";")) || path.startsWith(FIGURES_PATH + ";")) {
            writeProblem(response, HttpStatus.NOT_FOUND);
        } else if (preflight) {
            if (!exportRoute && !estimateRoute && !figureRoute && !"/api/v1/runs".equals(path)) {
                writeProblem(response, HttpStatus.NOT_FOUND);
            }
        } else {
            chain.doFilter(request, response);
        }
    }

    private void writeProblem(HttpServletResponse response, HttpStatus status) throws IOException {
        response.setStatus(status.value());
        response.setContentType(MediaType.APPLICATION_PROBLEM_JSON_VALUE);
        response.getOutputStream().write(json.writeValueAsBytes(ViewerErrors.problem(status)));
    }
}
