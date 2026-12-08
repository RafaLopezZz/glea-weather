package com.glea.weather.viewer;

import java.io.IOException;

import org.apache.catalina.connector.Request;
import org.apache.catalina.connector.Response;
import org.apache.catalina.core.StandardHost;
import org.apache.catalina.valves.ErrorReportValve;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.boot.tomcat.servlet.TomcatServletWebServerFactory;
import org.springframework.boot.web.server.WebServerFactoryCustomizer;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.MediaType;

import tools.jackson.databind.json.JsonMapper;

@Configuration(proxyBeanMethods = false)
@ConditionalOnWebApplication(type = ConditionalOnWebApplication.Type.SERVLET)
class ViewerTomcatErrors {

    @Bean
    WebServerFactoryCustomizer<TomcatServletWebServerFactory> viewerTomcatProblemResponses() {
        return factory -> factory.addContextCustomizers(context ->
                ((StandardHost) context.getParent()).setErrorReportValveClass(ProblemValve.class.getName()));
    }

    /** Mantiene el rechazo de barras codificadas en Tomcat y evita la página HTML por defecto. */
    public static final class ProblemValve extends ErrorReportValve {
        private final JsonMapper json = JsonMapper.builder().build();

        @Override
        protected void report(Request request, Response response, Throwable throwable) {
            int status = response.getStatus();
            if (status < 400 || response.getContentWritten() > 0 || !response.setErrorReported()) {
                return;
            }
            try {
                var writer = response.getReporter();
                if (writer != null) {
                    response.setContentType(MediaType.APPLICATION_PROBLEM_JSON_VALUE);
                    writer.write(json.writeValueAsString(ViewerErrors.problem(HttpStatusCode.valueOf(status))));
                    response.finishResponse();
                }
            } catch (IOException ignored) {
                // La conexión ya no permite escribir la respuesta.
            }
        }
    }
}
