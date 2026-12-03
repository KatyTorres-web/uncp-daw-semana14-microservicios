from rest_framework import permissions


class EsAdminOVendedorOSoloLectura(permissions.BasePermission):
    """Todos leen el catálogo; solo admin o vendedor (rol del JWT) lo modifican."""

    message = "Solo los roles admin o vendedor pueden modificar el catálogo."

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return getattr(request.user, "rol", None) in ("admin", "vendedor")
