"""Cliente de validación del ecosistema Auth + Catálogo (Florería).

Flujo: 1) login en auth-service -> JWT  2) consulta catálogo (público)
       3) crea producto con token (llamada inter-servicio)  4) maneja 401 / 429 / 503

Uso:
    pip install requests
    python cliente.py                                   # Docker Compose (puertos 8001 y 8002)
    python cliente.py --auth http://floreria.local --catalog http://floreria.local   # Kubernetes (Ingress)
    python cliente.py --solo-429                        # solo la prueba de throttling
"""
import argparse
import sys
import time
import uuid

import requests

OK, ERR, INFO = "[OK]", "[X]", "[>]"


def cabeceras(token=None):
    h = {"X-Request-ID": f"cliente-{uuid.uuid4().hex[:8]}", "Accept": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def manejar(respuesta, accion):
    """Traduce los códigos de error a mensajes claros (401 / 403 / 429 / 503)."""
    rid = respuesta.headers.get("X-Request-ID", "-")
    codigo = respuesta.status_code
    if codigo < 400:
        print(f"{OK} {accion}: HTTP {codigo}  (X-Request-ID={rid})")
    elif codigo == 401:
        print(f"{ERR} {accion}: 401 No autenticado -> {respuesta.json().get('detail')}  (X-Request-ID={rid})")
    elif codigo == 403:
        print(f"{ERR} {accion}: 403 Sin permiso -> {respuesta.json().get('detail')}")
    elif codigo == 429:
        print(f"{ERR} {accion}: 429 Demasiadas peticiones, reintentar en {respuesta.headers.get('Retry-After', '?')} s")
    elif codigo == 503:
        print(f"{ERR} {accion}: 503 Servicio no disponible -> {respuesta.json().get('detail')}")
    else:
        print(f"{ERR} {accion}: HTTP {codigo} -> {respuesta.text[:150]}")
    return respuesta


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--auth", default="http://127.0.0.1:8001")
    p.add_argument("--catalog", default="http://127.0.0.1:8002")
    p.add_argument("--usuario", default="admin")
    p.add_argument("--clave", default="Floreria2026!")
    p.add_argument("--solo-429", action="store_true")
    a = p.parse_args()
    catalogo = f"{a.catalog}/api/catalog/productos/"

    try:
        if not a.solo_429:
            print(f"\n{INFO} 1. Login en auth-service ({a.usuario})")
            r = manejar(requests.post(f"{a.auth}/api/auth/token/", json={"username": a.usuario, "password": a.clave},
                                      headers=cabeceras(), timeout=5), "Obtener JWT")
            if r.status_code != 200:
                sys.exit(1)
            token = r.json()["access"]
            print(f"    access token: {token[:40]}...")

            print(f"\n{INFO} 2. Consultar catálogo (público)")
            r = manejar(requests.get(catalogo, headers=cabeceras(), timeout=5), "GET productos")
            for prod in r.json()["results"][:5]:
                print(f"    - {prod['nombre']:<32} S/ {prod['precio']:>7}  stock {prod['stock']}")

            print(f"\n{INFO} 3. Crear producto con JWT (catalog -> auth inter-servicio)")
            nuevo = {"nombre": f"Ramo de prueba {uuid.uuid4().hex[:4]}", "categoria": 1, "precio": "49.90", "stock": 5}
            r = manejar(requests.post(catalogo, json=nuevo, headers=cabeceras(token), timeout=15), "POST producto")
            if r.status_code == 201:
                print(f"    creado_por = {r.json()['creado_por']} (dato obtenido de auth-service)")

            print(f"\n{INFO} 4. Errores controlados")
            manejar(requests.post(catalogo, json=nuevo, headers=cabeceras(), timeout=5), "POST sin token")
            manejar(requests.get(catalogo, headers=cabeceras("token.falso.123"), timeout=5), "GET con token falso")

        print(f"\n{INFO} 5. Throttling: 35 peticiones anónimas seguidas (límite 30/min)")
        for i in range(1, 36):
            r = requests.get(catalogo, headers=cabeceras(), timeout=5)
            if r.status_code == 429:
                manejar(r, f"Petición {i}")
                break
        else:
            print(f"{INFO} No se alcanzó el límite (puede estar configurado más alto).")
    except requests.ConnectionError:
        print(f"{ERR} No se pudo conectar. ¿Están levantados los servicios?")
        sys.exit(1)


if __name__ == "__main__":
    main()
