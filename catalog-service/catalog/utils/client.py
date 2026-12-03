"""Cliente HTTP inter-servicio: catalog-service -> auth-service.

- Timeout de conexión y de lectura (nunca se queda colgado).
- Reintentos con backoff exponencial (0.5s, 1s, 2s) solo ante errores transitorios.
- Propaga Authorization y X-Request-ID para el tracing de punta a punta.
"""
import logging

import requests
from django.conf import settings
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from catalog.middleware import request_id_actual

logger = logging.getLogger("catalog.client")


class AuthServiceNoDisponible(Exception):
    """auth-service no respondió tras los reintentos (se traduce a HTTP 503)."""


def _crear_sesion():
    reintentos = Retry(
        total=settings.AUTH_MAX_RETRIES,
        connect=settings.AUTH_MAX_RETRIES,
        read=settings.AUTH_MAX_RETRIES,
        backoff_factor=0.5,                       # espera 0.5s, 1s, 2s entre intentos
        status_forcelist=(502, 503, 504),         # solo errores transitorios
        allowed_methods=frozenset({"GET"}),       # solo métodos idempotentes
        raise_on_status=False,
    )
    sesion = requests.Session()
    sesion.mount("http://", HTTPAdapter(max_retries=reintentos))
    sesion.mount("https://", HTTPAdapter(max_retries=reintentos))
    return sesion


_sesion = _crear_sesion()


def _get(ruta, token=None):
    cabeceras = {"X-Request-ID": request_id_actual(), "Accept": "application/json"}
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    url = f"{settings.AUTH_SERVICE_URL.rstrip('/')}{ruta}"
    try:
        respuesta = _sesion.get(url, headers=cabeceras,
                                timeout=(settings.AUTH_TIMEOUT_CONNECT, settings.AUTH_TIMEOUT_READ))
    except requests.RequestException as error:
        logger.error("auth-service no disponible en %s: %s", ruta, error.__class__.__name__)
        raise AuthServiceNoDisponible(str(error)) from error
    if respuesta.status_code >= 500:
        logger.error("auth-service respondió %s en %s", respuesta.status_code, ruta)
        raise AuthServiceNoDisponible(f"HTTP {respuesta.status_code}")
    return respuesta


def obtener_usuario(token):
    """GET auth-service /api/auth/me/ con el token del cliente. Devuelve dict o None si el token no vale."""
    respuesta = _get("/api/auth/me/", token)
    return respuesta.json() if respuesta.status_code == 200 else None


def estado_auth():
    """Usado por /health/ del catálogo para reportar la dependencia."""
    try:
        return "up" if _get("/health/live/").status_code == 200 else "down"
    except AuthServiceNoDisponible:
        return "down"
