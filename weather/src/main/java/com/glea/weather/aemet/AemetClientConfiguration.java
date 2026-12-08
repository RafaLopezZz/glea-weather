package com.glea.weather.aemet;

import java.net.http.HttpClient;
import java.time.Clock;
import java.time.Duration;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

/** Configura el transporte HTTP de las peticiones a AEMET con tiempos de espera limitados y sin redirecciones. */
@Configuration(proxyBeanMethods = false)
public class AemetClientConfiguration {

    static final Duration CONNECT_TIMEOUT = Duration.ofSeconds(2);
    static final Duration READ_TIMEOUT = Duration.ofSeconds(2);

    /**
     * Proporciona el regulador compartido por las peticiones de inventario y de datos diarios.
     *
     * @return regulador con un intervalo mínimo de dos segundos entre inicios de peticiones
     */
    @Bean
    RequestPacer aemetRequestPacer() {
        return new RequestPacer(Duration.ofSeconds(2), Clock.systemUTC(), RequestPacer::sleep);
    }

    /**
     * Proporciona el constructor del cliente que usa el ejecutor, sin depender de
     * los valores predeterminados de Spring Boot.
     *
     * @return constructor de RestClient con tiempos de espera limitados para la
     *         conexión y la lectura, y con las redirecciones desactivadas
     */
    @Bean
    RestClient.Builder aemetRestClientBuilder() {
        JdkClientHttpRequestFactory requestFactory = new JdkClientHttpRequestFactory(httpClient());
        requestFactory.setReadTimeout(READ_TIMEOUT);
        return RestClient.builder().requestFactory(requestFactory);
    }

    /**
     * Crea el transporte del JDK con un tiempo de espera de conexión limitado y sin redirecciones.
     *
     * @return un cliente HTTP nuevo que no realiza ninguna petición hasta que se usa
     */
    static HttpClient httpClient() {
        return HttpClient.newBuilder()
                .connectTimeout(CONNECT_TIMEOUT)
                .followRedirects(HttpClient.Redirect.NEVER)
                .build();
    }
}
