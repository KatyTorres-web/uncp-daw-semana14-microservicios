"""Vistas del catalog-service."""
import logging
import time

from django.db import connection
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, AuthenticationFailed
from rest_framework.response import Response

from .middleware import METRICAS
from .models import Categoria, Producto
from .permissions import EsAdminOVendedorOSoloLectura
from .serializers import CategoriaSerializer, ProductoSerializer
from .utils.client import AuthServiceNoDisponible, estado_auth, obtener_usuario

logger = logging.getLogger("catalog")


class ServicioNoDisponible(APIException):
    status_code = 503
    default_detail = "auth-service no está disponible. Intente nuevamente en unos segundos."
    default_code = "dependency_unavailable"


class CategoriaViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Categoria.objects.all()
    serializer_class = CategoriaSerializer
    pagination_class = None


class ProductoViewSet(viewsets.ModelViewSet):
    """GET público; POST/PUT/PATCH/DELETE con JWT de rol admin o vendedor."""

    queryset = Producto.objects.select_related("categoria")
    serializer_class = ProductoSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, EsAdminOVendedorOSoloLectura]

    def perform_create(self, serializer):
        # Llamada inter-servicio: confirma el usuario en auth-service (con retries + timeout)
        try:
            usuario = obtener_usuario(self.request.auth)
        except AuthServiceNoDisponible:
            raise ServicioNoDisponible()
        if usuario is None:
            raise AuthenticationFailed("auth-service rechazó el token.")
        producto = serializer.save(creado_por=usuario["username"])
        logger.info("Producto creado id=%s por %s", producto.pk, usuario["username"])

    @action(detail=False, methods=["get"], permission_classes=[permissions.IsAuthenticated])
    def perfil(self, request):
        """GET /api/catalog/productos/perfil/ -> datos del usuario consultados a auth-service."""
        try:
            usuario = obtener_usuario(request.auth)
        except AuthServiceNoDisponible:
            raise ServicioNoDisponible()
        return Response({"usuario": usuario, "productos_creados": Producto.objects.filter(
            creado_por=request.user.username).count()})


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
    return JsonResponse({"status": "alive", "service": "catalog-service"})


@never_cache
def ready(request):
    """readinessProbe: depende SOLO de su BD (si auth cae, el catálogo sigue sirviendo lecturas)."""
    ok = _db_ok()
    return JsonResponse({"status": "ready" if ok else "not_ready"}, status=200 if ok else 503)


@never_cache
def health(request):
    """/health/: BD propia + dependencia auth-service. 503 si cae la BD; 'degraded' si cae auth."""
    inicio = time.perf_counter()
    db = _db_ok()
    auth = estado_auth()
    estado = "ok" if db and auth == "up" else ("degraded" if db else "error")
    return JsonResponse({
        "status": estado,
        "service": "catalog-service",
        "checks": {
            "database": {"engine": connection.vendor, "status": "up" if db else "down"},
            "auth-service": {"status": auth},
        },
        "latency_ms": round((time.perf_counter() - inicio) * 1000, 2),
        "timestamp": timezone.now().isoformat(),
    }, status=200 if db else 503)


def metrics(request):
    lineas = [
        "# HELP service_uptime_seconds Segundos desde que inició el proceso",
        "# TYPE service_uptime_seconds gauge",
        f'service_uptime_seconds{{service="catalog-service"}} {time.time() - METRICAS["inicio"]:.0f}',
        "# HELP http_requests_total Peticiones HTTP atendidas",
        "# TYPE http_requests_total counter",
    ]
    total = 0
    for (metodo, codigo), n in sorted(METRICAS["peticiones"].items()):
        lineas.append(f'http_requests_total{{service="catalog-service",method="{metodo}",status="{codigo}"}} {n}')
        total += n
    lineas += [
        "# HELP catalog_productos_total Productos registrados",
        "# TYPE catalog_productos_total gauge",
        f'catalog_productos_total {Producto.objects.count() if _db_ok() else 0}',
        "# HELP http_request_duration_avg_seconds Latencia promedio",
        "# TYPE http_request_duration_avg_seconds gauge",
        f'http_request_duration_avg_seconds{{service="catalog-service"}} {(METRICAS["latencia_total"] / total if total else 0):.4f}',
    ]
    return HttpResponse("\n".join(lineas) + "\n", content_type="text/plain; version=0.0.4")
