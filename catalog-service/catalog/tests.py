"""Pruebas del catalog-service.  python manage.py test"""
from datetime import datetime, timedelta, timezone
from unittest import mock

import jwt
from django.conf import settings
from django.core.cache import cache
from rest_framework.test import APITestCase

from .models import Categoria
from .utils.client import AuthServiceNoDisponible


def token(rol="admin", **extra):
    ahora = datetime.now(timezone.utc)
    payload = {"user_id": 1, "username": "ana", "rol": rol, "iat": ahora, "exp": ahora + timedelta(minutes=5),
               "iss": settings.JWT_ISSUER, "aud": settings.JWT_AUDIENCE, **extra}
    return jwt.encode(payload, settings.JWT_SIGNING_KEY, algorithm="HS256")


class CatalogTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.cat = Categoria.objects.create(nombre="Ramos", slug="ramos")
        self.datos = {"nombre": "Ramo de rosas", "categoria": self.cat.pk, "precio": "50.00", "stock": 3}

    def test_lectura_publica(self):
        self.assertEqual(self.client.get("/api/catalog/productos/").status_code, 200)

    def test_crear_sin_token_401(self):
        self.assertEqual(self.client.post("/api/catalog/productos/", self.datos).status_code, 401)

    def test_token_con_otra_firma_401(self):
        malo = jwt.encode({"user_id": 1, "exp": 9999999999, "iat": 1}, "otra-clave", algorithm="HS256")
        r = self.client.get("/api/catalog/productos/", HTTP_AUTHORIZATION=f"Bearer {malo}")
        self.assertEqual(r.status_code, 401)

    def test_cliente_no_puede_crear_403(self):
        r = self.client.post("/api/catalog/productos/", self.datos, HTTP_AUTHORIZATION=f"Bearer {token('cliente')}")
        self.assertEqual(r.status_code, 403)

    @mock.patch("catalog.views.obtener_usuario", return_value={"username": "ana"})
    def test_admin_crea_y_se_consulta_auth(self, _):
        r = self.client.post("/api/catalog/productos/", self.datos, HTTP_AUTHORIZATION=f"Bearer {token()}")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["creado_por"], "ana")

    @mock.patch("catalog.views.obtener_usuario", side_effect=AuthServiceNoDisponible("caído"))
    def test_auth_caido_503(self, _):
        r = self.client.post("/api/catalog/productos/", self.datos, HTTP_AUTHORIZATION=f"Bearer {token()}")
        self.assertEqual(r.status_code, 503)
