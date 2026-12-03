"""Middlewares del catalog-service: X-Request-ID (tracing), métricas y validación JWT."""
import logging
import threading
import time
import uuid
from collections import Counter

import jwt
from django.conf import settings
from django.http import JsonResponse

_local = threading.local()

# Métricas en memoria (por proceso). Se exponen en /metrics/ formato Prometheus.
METRICAS = {"inicio": time.time(), "peticiones": Counter(), "latencia_total": 0.0}
_lock = threading.Lock()


def request_id_actual():
    return getattr(_local, "request_id", "-")


class RequestIDLogFilter(logging.Filter):
    """Agrega el request_id a cada línea de log."""

    def filter(self, record):
        record.request_id = request_id_actual()
        return True


class RequestIDMiddleware:
    """Reutiliza el X-Request-ID recibido (o genera uno) y lo devuelve en la respuesta."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.request_id = request_id
        _local.request_id = request_id
        inicio = time.perf_counter()

        response = self.get_response(request)

        duracion = time.perf_counter() - inicio
        response["X-Request-ID"] = request_id
        with _lock:
            METRICAS["peticiones"][(request.method, response.status_code)] += 1
            METRICAS["latencia_total"] += duracion
        if not request.path.startswith(("/health/", "/metrics/")):
            logging.getLogger("catalog.access").info(
                "%s %s %s %.1fms", request.method, request.path, response.status_code, duracion * 1000)
        _local.request_id = "-"
        return response


class JWTValidationMiddleware:
    """Valida el JWT del header 'Authorization: Bearer <token>' emitido por auth-service.

    - Sin header: la petición sigue como anónima (DRF decide si la ruta lo permite).
    - Token inválido, vencido, con otra firma, emisor o audiencia: 401 inmediato.
    - Token válido: deja el payload en request.jwt_payload (sin consultar la BD de auth).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.jwt_payload = None
        cabecera = request.headers.get("Authorization", "")
        if cabecera.startswith("Bearer "):
            token = cabecera.split(" ", 1)[1].strip()
            try:
                request.jwt_payload = jwt.decode(
                    token, settings.JWT_SIGNING_KEY, algorithms=["HS256"],
                    audience=settings.JWT_AUDIENCE, issuer=settings.JWT_ISSUER,
                    options={"require": ["exp", "iat", "user_id"]},
                )
                request.jwt_token = token
            except jwt.ExpiredSignatureError:
                return self._401("El token expiró.", "token_expired")
            except jwt.InvalidTokenError as error:
                logging.getLogger("catalog.jwt").warning("Token rechazado: %s", error.__class__.__name__)
                return self._401("Token inválido.", "token_invalid")
        return self.get_response(request)

    @staticmethod
    def _401(detalle, codigo):
        respuesta = JsonResponse({"detail": detalle, "code": codigo}, status=401)
        respuesta["WWW-Authenticate"] = 'Bearer realm="catalog-service"'
        return respuesta
