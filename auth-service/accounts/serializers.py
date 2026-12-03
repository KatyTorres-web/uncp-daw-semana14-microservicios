"""Serializadores del auth-service."""
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import Perfil

User = get_user_model()


def rol_de(usuario):
    if usuario.is_staff:
        return Perfil.Rol.ADMIN
    perfil = getattr(usuario, "perfil", None)
    return perfil.rol if perfil else Perfil.Rol.CLIENTE


class TokenConRolSerializer(TokenObtainPairSerializer):
    """Agrega username y rol al JWT: catalog-service los lee sin consultar la BD de auth."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["username"] = user.username
        token["rol"] = rol_de(user)
        return token


class RegistroSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = ("id", "username", "email", "password")

    def validate_password(self, valor):
        validate_password(valor)
        return valor

    def create(self, datos):
        usuario = User.objects.create_user(**datos)
        Perfil.objects.create(usuario=usuario)
        return usuario


class UsuarioSerializer(serializers.ModelSerializer):
    rol = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "username", "email", "rol", "last_login")

    def get_rol(self, obj) -> str:
        return rol_de(obj)
