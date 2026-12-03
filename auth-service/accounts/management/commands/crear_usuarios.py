"""Crea usuarios de prueba (idempotente).  python manage.py crear_usuarios"""
import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from accounts.models import Perfil

USUARIOS = [
    # username, rol, is_staff
    ("admin", Perfil.Rol.ADMIN, True),
    ("vendedor1", Perfil.Rol.VENDEDOR, False),
    ("cliente1", Perfil.Rol.CLIENTE, False),
]


class Command(BaseCommand):
    help = "Crea los usuarios de prueba de la florería"

    def handle(self, *args, **opciones):
        clave = os.environ.get("DEMO_PASSWORD", "Floreria2026!")
        User = get_user_model()
        for username, rol, staff in USUARIOS:
            usuario, creado = User.objects.get_or_create(
                username=username, defaults={"email": f"{username}@floreria.pe", "is_staff": staff, "is_superuser": staff})
            if creado:
                usuario.set_password(clave)
                usuario.save()
            Perfil.objects.update_or_create(usuario=usuario, defaults={"rol": rol})
        self.stdout.write(self.style.SUCCESS(f"[OK] {len(USUARIOS)} usuarios listos (admin, vendedor1, cliente1)"))
