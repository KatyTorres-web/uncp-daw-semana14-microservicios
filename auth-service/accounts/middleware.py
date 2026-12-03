"""X-Request-ID (tracing) y métricas básicas del servicio."""
import logging
import threading
import time
import uuid
from collections import Counter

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
            logging.getLogger("accounts.access").info(
                "%s %s %s %.1fms", request.method, request.path, response.status_code, duracion * 1000)
        _local.request_id = "-"
        return response
