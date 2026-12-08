package com.glea.weather.aemet;

import java.util.Arrays;

/**
 * Bytes exactos de una respuesta "datos" de AEMET, junto con su Content-Type.
 * Los bytes no se decodifican ni se reescriben; se conserva la codificación
 * para que Python pueda leerlos más adelante.
 */
public record AemetPayload(byte[] body, String contentType) {

    public AemetPayload {
        if (body == null || body.length == 0) {
            throw new IllegalArgumentException("AEMET payload must not be empty.");
        }
        body = body.clone();
    }

    @Override
    public byte[] body() {
        return body.clone();
    }

    @Override
    public boolean equals(Object other) {
        return other instanceof AemetPayload that
                && Arrays.equals(body, that.body)
                && java.util.Objects.equals(contentType, that.contentType);
    }

    @Override
    public int hashCode() {
        return 31 * Arrays.hashCode(body) + java.util.Objects.hashCode(contentType);
    }

    @Override
    public String toString() {
        return "AemetPayload[" + body.length + " bytes, contentType=" + contentType + "]";
    }
}
