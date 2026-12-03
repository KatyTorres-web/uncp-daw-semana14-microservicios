"""Pruebas del auth-service.  python manage.py test"""
import jwt
from django.conf import settings
from django.core.cache import cache
from rest_framework.test import APITestCase


class AuthTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.client.post("/api/auth/register/", {"username": "ana", "email": "ana@x.pe", "password": "Rosas2026!"})

    def test_login_emite_jwt_con_rol(self):
        r = self.client.post("/api/auth/token/", {"username": "ana", "password": "Rosas2026!"})
        self.assertEqual(r.status_code, 200)
        datos = jwt.decode(r.data["access"], settings.SIMPLE_JWT["SIGNING_KEY"], algorithms=["HS256"],
                           audience="floreria", issuer="auth-service")
        self.assertEqual(datos["username"], "ana")
        self.assertEqual(datos["rol"], "cliente")

    def test_me_requiere_token(self):
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

    def test_request_id_se_propaga(self):
        r = self.client.get("/health/live/", HTTP_X_REQUEST_ID="abc-123")
        self.assertEqual(r["X-Request-ID"], "abc-123")
