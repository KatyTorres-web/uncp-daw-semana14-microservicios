"""Modelos del catalog-service (base de datos propia: catalog_db).

No hay ForeignKey a usuarios: los usuarios viven en auth-service.
Solo se guarda el username que viene en el JWT (sin joins entre servicios).
"""
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models


class Categoria(models.Model):
    nombre = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(unique=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Producto(models.Model):
    nombre = models.CharField(max_length=100)
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name="productos")
    precio = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal("0.50"))])
    stock = models.PositiveIntegerField(default=0)
    creado_por = models.CharField(max_length=150, blank=True)  # username obtenido de auth-service
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nombre"]
        indexes = [models.Index(fields=["precio"])]

    def __str__(self):
        return self.nombre
