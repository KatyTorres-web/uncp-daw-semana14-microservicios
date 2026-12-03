"""Vistas del auth-service: JWT, registro, perfil, health y métricas."""
import logging
import time

from django.db import connection
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .middleware import METRICAS
from .serializers import RegistroSerializer, TokenConRolSerializer, UsuarioSerializer

logger = logging.getLogger("accounts")


class LoginView(TokenObtainPairView):
    """POST /api/auth/token/ -> {access, refresh}. Limitado a 10 intentos/min (fuerza bruta)."""

    serializer_class = TokenConRolSerializer
    throttle_scope = "login"
    throttle_classes = [ScopedRateThrottle]


class RegistroView(generics.CreateAPIView):
    """POST /api/auth/register/ -> crea un usuario con rol cliente."""

    serializer_class = RegistroSerializer
    permission_classes = [permissions.AllowAny]


class PerfilView(APIView):
    """GET /api/auth/me/ -> datos del usuario dueño del token (lo usa catalog-service)."""

    def get(self, request):
        logger.info("Perfil consultado por %s", request.user.username)
        return Response(UsuarioSerializer(request.user).data)


# ----------------------------------------------------------------------------- Salud
def _db_ok():
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return True
    except Exception as error:
        logger.error("Base de datos no disponible: %s", error.__class__.__name__)
        return False


@never_cache
def live(request):
    """livenessProbe: el proceso responde (no toca la BD para no reiniciar por una caída de la BD)."""
    return JsonResponse({"status": "alive", "service": "auth-service"})


@never_cache
def ready(request):
    """readinessProbe: solo recibe tráfico si su BD responde."""
    ok = _db_ok()
    return JsonResponse({"status": "ready" if ok else "not_ready"}, status=200 if ok else 503)


@never_cache
def health(request):
    """/health/: estado completo del servicio y sus dependencias."""
    inicio = time.perf_counter()
    db = _db_ok()
    return JsonResponse({
        "status": "ok" if db else "error",
        "service": "auth-service",
        "checks": {"database": {"engine": connection.vendor, "status": "up" if db else "down"}},
        "latency_ms": round((time.perf_counter() - inicio) * 1000, 2),
        "timestamp": timezone.now().isoformat(),
    }, status=200 if db else 503)


def metrics(request):
    """/metrics/: métricas básicas en formato Prometheus."""
    lineas = [
        "# HELP service_uptime_seconds Segundos desde que inició el proceso",
        "# TYPE service_uptime_seconds gauge",
        f'service_uptime_seconds{{service="auth-service"}} {time.time() - METRICAS["inicio"]:.0f}',
        "# HELP http_requests_total Peticiones HTTP atendidas",
        "# TYPE http_requests_total counter",
    ]
    total = 0
    for (metodo, codigo), n in sorted(METRICAS["peticiones"].items()):
        lineas.append(f'http_requests_total{{service="auth-service",method="{metodo}",status="{codigo}"}} {n}')
        total += n
    promedio = METRICAS["latencia_total"] / total if total else 0
    lineas += [
        "# HELP http_request_duration_avg_seconds Latencia promedio",
        "# TYPE http_request_duration_avg_seconds gauge",
        f'http_request_duration_avg_seconds{{service="auth-service"}} {promedio:.4f}',
    ]
    return HttpResponse("\n".join(lineas) + "\n", content_type="text/plain; version=0.0.4")
