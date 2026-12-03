from rest_framework import serializers

from .models import Categoria, Producto


class CategoriaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categoria
        fields = ("id", "nombre", "slug")


class ProductoSerializer(serializers.ModelSerializer):
    categoria_nombre = serializers.CharField(source="categoria.nombre", read_only=True)
    disponible = serializers.SerializerMethodField()

    class Meta:
        model = Producto
        fields = ("id", "nombre", "categoria", "categoria_nombre", "precio", "stock", "disponible",
                  "creado_por", "creado_en")
        read_only_fields = ("creado_por", "creado_en")

    def get_disponible(self, obj) -> bool:
        return obj.stock > 0
