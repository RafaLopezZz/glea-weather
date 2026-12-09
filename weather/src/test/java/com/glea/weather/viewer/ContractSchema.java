package com.glea.weather.viewer;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.assertj.MvcTestResult;

import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * Valida un cuerpo JSON contra un esquema del contrato sin dependencias nuevas.
 *
 * Solo admite las palabras clave que usan openapi-v1.json y story-index.schema.json; cualquier otra
 * hace fallar la validación para que un cambio del contrato no se ignore en silencio. Los $ref a otro
 * fichero se resuelven en el mismo directorio. contentMediaType es solo una anotación.
 */
final class ContractSchema {

    private static final Set<String> ANNOTATIONS = Set.of("description", "title", "$schema", "$id", "$defs");
    private static final Set<String> KEYWORDS = Set.of("type", "required", "additionalProperties", "properties",
            "items", "$ref", "enum", "const", "minimum", "maximum", "minLength", "minItems", "maxItems", "pattern",
            "format", "if", "then", "else", "uniqueItems", "allOf", "oneOf", "anyOf", "contentMediaType");
    private static final JsonMapper JSON = JsonMapper.builder().build();

    private final Path file;
    private final JsonNode document;
    private final Map<Path, ContractSchema> external;

    private ContractSchema(Path file, JsonNode document, Map<Path, ContractSchema> external) {
        this.file = file;
        this.document = document;
        this.external = external;
    }

    static ContractSchema load(Path file) throws IOException {
        Path normalized = file.toAbsolutePath().normalize();
        return new ContractSchema(normalized, JSON.readTree(Files.readAllBytes(normalized)), new HashMap<>());
    }

    JsonNode root() {
        return document;
    }

    /** Errores de validación del valor frente al esquema en la ruta JSON Pointer indicada ("" es la raíz). */
    List<String> errors(String schemaPointer, JsonNode value) {
        List<String> errors = new ArrayList<>();
        validate(document.at(schemaPointer), value, "$", errors);
        return errors;
    }

    /** Errores de una respuesta GET frente a la operación del contrato: estado, tipo, cabeceras y cuerpo JSON. */
    List<String> responseErrors(String path, int status, String mediaType, Map<String, String> headers, byte[] body) {
        List<String> errors = new ArrayList<>();
        JsonNode response = document.path("paths").path(path).path("get").path("responses").path(String.valueOf(status));
        if (response.isMissingNode()) {
            return List.of(path + ": status " + status + " not in the contract");
        }
        JsonNode content = response.path("content").path(mediaType);
        if (content.isMissingNode()) {
            return List.of(path + ": media type " + mediaType + " not in the contract");
        }
        for (String name : response.path("headers").propertyNames()) {
            String value = headers.get(name);
            if (value != null) {
                validate(response.path("headers").path(name).path("schema"), JSON.getNodeFactory().stringNode(value),
                        "header " + name, errors);
            }
        }
        if (mediaType.endsWith("json")) {
            validate(content.path("schema"), JSON.readTree(body), "$", errors);
        }
        return errors;
    }

    /** Igual que {@link #responseErrors(String, int, String, Map, byte[])} para una respuesta de MockMvc. */
    List<String> responseErrors(String path, MvcTestResult result) {
        var response = result.getResponse();
        Map<String, String> headers = new HashMap<>();
        for (String name : response.getHeaderNames()) {
            headers.put(name, response.getHeader(name));
        }
        String type = "";
        if (response.getContentType() != null) {
            MediaType media = MediaType.parseMediaType(response.getContentType());
            type = media.getType() + "/" + media.getSubtype();
        }
        return responseErrors(path, response.getStatus(), type, headers, response.getContentAsByteArray());
    }

    private void validate(JsonNode schema, JsonNode value, String at, List<String> errors) {
        if (schema.isMissingNode() || !schema.isObject()) {
            errors.add(at + ": unknown schema");
            return;
        }
        for (String keyword : schema.propertyNames()) {
            if (!KEYWORDS.contains(keyword) && !ANNOTATIONS.contains(keyword)) {
                errors.add(at + ": unsupported keyword " + keyword);
            }
        }
        if (schema.has("$ref")) {
            String ref = schema.path("$ref").stringValue();
            int hash = ref.indexOf('#');
            String fragment = hash < 0 ? "" : ref.substring(hash + 1);
            if (hash == 0) {
                validate(document.at(fragment), value, at, errors);
            } else {
                // Un $ref a otro fichero se resuelve junto a este y sus $ref internos, en ese fichero.
                ContractSchema target = referenced(file.resolveSibling(hash < 0 ? ref : ref.substring(0, hash)));
                target.validate(target.document.at(fragment), value, at, errors);
            }
        }
        if (schema.has("type") && !typeMatches(schema.path("type"), value)) {
            errors.add(at + ": type " + schema.path("type") + " expected");
            return;
        }
        if (schema.has("const") && !equal(schema.path("const"), value)) {
            errors.add(at + ": const " + schema.path("const") + " expected");
        }
        if (schema.has("enum")) {
            boolean found = false;
            for (JsonNode option : schema.path("enum")) {
                found |= equal(option, value);
            }
            if (!found) {
                errors.add(at + ": not in enum " + schema.path("enum"));
            }
        }
        if (value.isNumber()) {
            if (schema.has("minimum") && value.doubleValue() < schema.path("minimum").doubleValue()) {
                errors.add(at + ": below minimum");
            }
            if (schema.has("maximum") && value.doubleValue() > schema.path("maximum").doubleValue()) {
                errors.add(at + ": above maximum");
            }
        }
        if (value.isString()) {
            String text = value.stringValue();
            if (schema.has("minLength") && text.codePointCount(0, text.length()) < schema.path("minLength").intValue()) {
                errors.add(at + ": shorter than minLength");
            }
            if (schema.has("pattern") && !Pattern.compile(schema.path("pattern").stringValue()).matcher(text).find()) {
                errors.add(at + ": does not match pattern");
            }
            if (schema.has("format") && !formatMatches(schema.path("format").stringValue(), text)) {
                errors.add(at + ": invalid " + schema.path("format").stringValue());
            }
        }
        if (value.isArray()) {
            if (schema.has("minItems") && value.size() < schema.path("minItems").intValue()) {
                errors.add(at + ": fewer than minItems");
            }
            if (schema.has("maxItems") && value.size() > schema.path("maxItems").intValue()) {
                errors.add(at + ": more than maxItems");
            }
            if (schema.has("items")) {
                for (int i = 0; i < value.size(); i++) {
                    validate(schema.path("items"), value.get(i), at + "[" + i + "]", errors);
                }
            }
            if (schema.path("uniqueItems").asBoolean(false)) {
                Set<JsonNode> seen = new HashSet<>();
                for (JsonNode item : value) {
                    if (!seen.add(item)) {
                        errors.add(at + ": duplicate items");
                    }
                }
            }
        }
        if (value.isObject()) {
            for (JsonNode name : schema.path("required")) {
                if (!value.has(name.stringValue())) {
                    errors.add(at + ": missing " + name.stringValue());
                }
            }
            JsonNode properties = schema.path("properties");
            for (String name : value.propertyNames()) {
                if (properties.has(name)) {
                    validate(properties.path(name), value.path(name), at + "." + name, errors);
                } else if (schema.has("additionalProperties") && !schema.path("additionalProperties").asBoolean(true)) {
                    errors.add(at + ": unexpected property " + name);
                }
            }
        }
        if (schema.has("if")) {
            List<String> condition = new ArrayList<>();
            validate(schema.path("if"), value, at, condition);
            String branch = condition.isEmpty() ? "then" : "else";
            if (schema.has(branch)) {
                validate(schema.path(branch), value, at, errors);
            }
        }
        for (JsonNode part : schema.path("allOf")) {
            validate(part, value, at, errors);
        }
        if (schema.has("anyOf") || schema.has("oneOf")) {
            String keyword = schema.has("anyOf") ? "anyOf" : "oneOf";
            int matches = 0;
            for (JsonNode part : schema.path(keyword)) {
                List<String> partErrors = new ArrayList<>();
                validate(part, value, at, partErrors);
                matches += partErrors.isEmpty() ? 1 : 0;
            }
            if (matches == 0 || ("oneOf".equals(keyword) && matches != 1)) {
                errors.add(at + ": " + keyword + " not satisfied");
            }
        }
    }

    private ContractSchema referenced(Path target) {
        Path normalized = target.normalize();
        return external.computeIfAbsent(normalized, path -> {
            try {
                return new ContractSchema(path, JSON.readTree(Files.readAllBytes(path)), external);
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        });
    }

    private static boolean typeMatches(JsonNode type, JsonNode value) {
        if (type.isArray()) {
            for (JsonNode option : type) {
                if (typeMatches(option, value)) {
                    return true;
                }
            }
            return false;
        }
        return switch (type.stringValue()) {
            case "object" -> value.isObject();
            case "array" -> value.isArray();
            case "string" -> value.isString();
            case "number" -> value.isNumber();
            case "integer" -> value.isIntegralNumber()
                    || (value.isNumber() && value.doubleValue() == Math.rint(value.doubleValue()));
            case "boolean" -> value.isBoolean();
            case "null" -> value.isNull();
            default -> false;
        };
    }

    private static boolean equal(JsonNode expected, JsonNode value) {
        if (expected.isNumber() && value.isNumber()) {
            return expected.decimalValue().compareTo(value.decimalValue()) == 0;
        }
        return expected.equals(value);
    }

    private static boolean formatMatches(String format, String text) {
        try {
            switch (format) {
                case "date" -> LocalDate.parse(text);
                case "date-time" -> OffsetDateTime.parse(text);
                default -> {
                    return false;
                }
            }
            return true;
        } catch (DateTimeParseException e) {
            return false;
        }
    }
}
