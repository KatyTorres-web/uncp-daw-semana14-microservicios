"""Modelos del auth-service. Solo este servicio conoce a los usuarios."""
from django.conf import settings
from django.db import models


class Perfil(models.Model):
    class Rol(models.TextChoices):
        CLIENTE = "cliente", "Cliente"
        VENDEDOR = "vendedor", "Vendedor"
        ADMIN = "admin", "Administrador"

    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil")
    rol = models.CharField(max_length=10, choices=Rol.choices, default=Rol.CLIENTE)

    def __str__(self):
        return f"{self.usuario.username} ({self.rol})"
