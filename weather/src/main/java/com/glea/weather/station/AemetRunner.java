package com.glea.weather.station;

import java.net.URI;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.client.HttpStatusCodeException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

import com.glea.weather.aemet.RequestPacer;

import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * Lee y valida el inventario de estaciones de AEMET y busca la estación en el catálogo JDBC.
 * La clave de la API solo se envía al punto de acceso fijo del inventario.
 * Antes de solicitar la URL de datos devuelta, se comprueba que usa HTTPS
 * y que su servidor está en la lista de permitidos.
 */
@Component
public class AemetRunner {

    private static final String STATION_ID = "7211B";
    private static final String INVENTORY_URL = "https://opendata.aemet.es/opendata/api/valores/climatologicos/inventarioestaciones/estaciones/"
            + STATION_ID;

    private final RestClient restClient;
    private final String apiKey;
    private final RequestPacer pacer;
    private final StationRepository stationRepository;
    private final JsonMapper jsonMapper = JsonMapper.builder().build();

    /**
     * Crea el ejecutor con el constructor de clientes compartido de Spring.
     *
     * @param builder           constructor de clientes configurado
     * @param apiKey            credencial configurada, que puede faltar o estar en blanco
     * @param stationRepository catálogo de estaciones
     * @param pacer             limitador compartido para las peticiones a AEMET
     */
    public AemetRunner(RestClient.Builder builder, @Value("${AEMET_API_KEY:}") String apiKey,
            StationRepository stationRepository, RequestPacer pacer) {
        this.restClient = builder.build();
        this.apiKey = apiKey;
        this.stationRepository = stationRepository;
        this.pacer = pacer;
    }

    /**
     * Devuelve el identificador existente o generado en el catálogo tras validar toda la respuesta.
     */
    public long importStationInventory() {
        if (apiKey == null || apiKey.isBlank()) {
            throw new IllegalStateException("AEMET API key is missing or invalid.");
        }

        String envelopeBody = request(URI.create(INVENTORY_URL), true, "inventory");
        if (envelopeBody == null || envelopeBody.isBlank()) {
            throw new IllegalStateException("AEMET inventory response body is empty.");
        }

        JsonNode envelope = parseJson(envelopeBody, "AEMET inventory response is not valid JSON.");
        if (envelope == null || !envelope.isObject()) {
            throw new IllegalStateException("AEMET inventory response must be an object.");
        }
        JsonNode status = envelope.get("estado");
        if (status == null || !status.isInt()) {
            throw new IllegalStateException("AEMET inventory response has invalid estado.");
        }
        if (status.intValue() != 200) {
            throw new IllegalStateException("AEMET application request failed.");
        }
        JsonNode dataUrl = envelope.get("datos");
        if (dataUrl == null || !dataUrl.isString() || dataUrl.stringValue().isBlank()) {
            throw new IllegalStateException("Missing datos URL.");
        }

        URI uri;
        try {
            uri = URI.create(dataUrl.stringValue());
        } catch (IllegalArgumentException exception) {
            throw new IllegalStateException("Invalid datos URL.");
        }
        if (!"https".equals(uri.getScheme())
                || !"opendata.aemet.es".equals(uri.getHost())
                || (uri.getPort() != 443 && uri.getPort() != -1)
                || uri.getUserInfo() != null) {
            throw new IllegalStateException("Invalid datos URL.");
        }

        String dataBody = request(uri, false, "data");
        if (dataBody == null || dataBody.isBlank()) {
            throw new IllegalStateException("Downloaded station data response body is empty.");
        }
        JsonNode stations = parseJson(dataBody, "Downloaded content is not valid JSON.");
        if (stations == null || !stations.isArray()) {
            throw new IllegalStateException("Downloaded station data must be an array.");
        }
        if (stations.isEmpty()) {
            throw new IllegalStateException("Downloaded station data must not be empty.");
        }
        StationValidator validator = new StationValidator();
        for (JsonNode station : stations) {
            if (!station.isObject()) {
                throw new IllegalStateException("Downloaded station entry must be an object.");
            }
            JsonNode identifier = station.get("indicativo");
            if (identifier == null || identifier.isNull()) {
                throw new IllegalStateException("Station identifier is missing.");
            }
            if (!identifier.isString()) {
                throw new IllegalStateException("Station identifier must be a string.");
            }
            if (identifier.stringValue().isBlank()) {
                throw new IllegalStateException("Station identifier must not be blank.");
            }

            if (!STATION_ID.equals(identifier.stringValue())) {
                throw new IllegalStateException("Station identifier does not match requested station.");
            }
            validator.validate("AEMET", identifier.stringValue());
            JsonNode name = station.get("nombre");
            if (name != null && !name.isNull() && !name.isString()) {
                throw new IllegalStateException("Station name must be a string or null.");
            }
        }

        // Todas las entradas se refieren a la estación solicitada: resuélvela una sola vez tras validarlas.
        JsonNode station = stations.get(0);
        String identifier = station.get("indicativo").stringValue();
        JsonNode name = station.get("nombre");
        String stationName = name == null || name.isNull() ? null : name.stringValue();
        return stationRepository.findId("AEMET", identifier)
                .orElseGet(() -> stationRepository.save("AEMET", identifier, stationName));
    }

    /**
     * Ejecuta una petición y traduce los errores HTTP o de transporte sin conservar sus causas.
     *
     * @param uri           URI validada de la petición
     * @param includeApiKey indica si es la petición al punto de acceso fijo del inventario
     * @param stage         etiqueta de la etapa, segura para el mensaje de la excepción
     * @return cuerpo de la respuesta, que puede ser {@code null}
     * @throws IllegalStateException si falla la petición HTTP o el transporte
     */
    private String request(URI uri, boolean includeApiKey, String stage) {
        pacer.beforeRequest();
        try {
            RestClient.RequestHeadersSpec<?> request = restClient.get().uri(uri);
            if (includeApiKey) {
                request.header("api_key", apiKey);
            }
            return request.retrieve()
                    .onStatus(status -> status.is3xxRedirection(),
                            (httpRequest, response) -> {
                                throw new IllegalStateException(
                                        "AEMET " + stage
                                                + " HTTP request failed. Status: "
                                                + response.getStatusCode().value());
                            })
                    .body(String.class);
        } catch (HttpStatusCodeException exception) {
            throw new IllegalStateException("AEMET " + stage + " HTTP request failed. Status: "
                    + exception.getStatusCode().value());
        } catch (RestClientException exception) {
            throw new IllegalStateException("AEMET " + stage + " transport request failed.");
        }
    }

    /**
     * Analiza el cuerpo de la respuesta y descarta los detalles del analizador
     * que podrían incluir parte del contenido recibido.
     *
     * @param body    texto de la respuesta
     * @param message mensaje de error de la etapa, sin datos sensibles
     * @return árbol JSON resultante; puede ser {@code null} si la raíz del JSON es {@code null}
     * @throws IllegalStateException si el cuerpo contiene JSON mal formado
     */
    private JsonNode parseJson(String body, String message) {
        try {
            return jsonMapper.readTree(body);
        } catch (JacksonException exception) {
            throw new IllegalStateException(message);
        }
    }
}
