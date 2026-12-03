"""Conecta el payload validado por JWTValidationMiddleware con DRF."""
from rest_framework.authentication import BaseAuthentication


class UsuarioJWT:
    """Usuario 'virtual' construido desde el token (el catálogo no tiene tabla de usuarios)."""

    is_authenticated = True
    is_anonymous = False

    def __init__(self, payload):
        self.id = self.pk = payload.get("user_id")
        self.username = payload.get("username", "")
        self.rol = payload.get("rol", "cliente")

    def __str__(self):
        return self.username


class JWTDesdeMiddleware(BaseAuthentication):
    def authenticate(self, request):
        payload = getattr(request._request, "jwt_payload", None)
        if not payload:
            return None
        return UsuarioJWT(payload), request._request.jwt_token

    def authenticate_header(self, request):
        return 'Bearer realm="catalog-service"'  # hace que DRF responda 401 (no 403) sin token
