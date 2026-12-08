package com.glea.weather.viewer;

import jakarta.servlet.RequestDispatcher;
import jakarta.servlet.http.HttpServletRequest;

import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.boot.webmvc.error.ErrorController;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.context.request.WebRequest;
import org.springframework.web.servlet.mvc.method.annotation.ResponseEntityExceptionHandler;

/** Usa el mismo formato de error para fallos de la aplicación y del enrutamiento. */
@RestControllerAdvice
@ConditionalOnWebApplication(type = ConditionalOnWebApplication.Type.SERVLET)
class ViewerErrors extends ResponseEntityExceptionHandler {

    @Override
    protected ResponseEntity<Object> handleExceptionInternal(Exception exception, Object body, HttpHeaders headers,
            HttpStatusCode status, WebRequest request) {
        return ResponseEntity.status(status).headers(headers).contentType(MediaType.APPLICATION_PROBLEM_JSON)
                .body(problem(status));
    }

    @ExceptionHandler(Exception.class)
    ResponseEntity<Problem> unexpected() {
        return response(HttpStatus.INTERNAL_SERVER_ERROR);
    }

    private static ResponseEntity<Problem> response(HttpStatusCode status) {
        return ResponseEntity.status(status).contentType(MediaType.APPLICATION_PROBLEM_JSON).body(problem(status));
    }

    static Problem problem(HttpStatusCode code) {
        HttpStatus status = HttpStatus.resolve(code.value());
        String title = status == null ? "Request Failed" : status.getReasonPhrase();
        String detail = switch (code.value()) {
            case 400 -> "The request contains missing or invalid values.";
            case 403 -> "The origin or method is not allowed for this cross-origin request.";
            case 404 -> "The requested resource is not available.";
            case 405 -> "The requested method is not allowed.";
            case 500 -> "The server could not complete the request.";
            default -> "The request could not be completed.";
        };
        return new Problem(title, code.value(), detail);
    }

    record Problem(String title, int status, String detail) {}

    /** Cubre errores que el contenedor reenvía fuera de la resolución de excepciones de MVC. */
    @RestController
    @ConditionalOnWebApplication(type = ConditionalOnWebApplication.Type.SERVLET)
    static final class ServletErrors implements ErrorController {
        @RequestMapping("/error")
        ResponseEntity<Problem> error(HttpServletRequest request) {
            Object status = request.getAttribute(RequestDispatcher.ERROR_STATUS_CODE);
            return response(status instanceof Integer code && code >= 400 && code <= 599
                    ? HttpStatusCode.valueOf(code) : HttpStatus.NOT_FOUND);
        }
    }
}
