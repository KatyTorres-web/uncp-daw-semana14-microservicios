"""Carga el catálogo inicial de la florería (idempotente).  python manage.py poblar_catalogo"""
from django.core.management.base import BaseCommand

from catalog.models import Categoria, Producto

CATEGORIAS = [("Ramos", "ramos"), ("Arreglos florales", "arreglos"), ("Plantas", "plantas"), ("Coronas", "coronas")]
PRODUCTOS = [
    ("Ramo de 12 rosas rojas", "ramos", "89.90", 15), ("Ramo de girasoles", "ramos", "65.00", 10),
    ("Ramo de tulipanes", "ramos", "110.00", 0), ("Arreglo de lirios", "arreglos", "120.00", 6),
    ("Arreglo de rosas y orquídeas", "arreglos", "180.00", 4), ("Orquídea Phalaenopsis", "plantas", "75.50", 8),
    ("Suculenta en maceta", "plantas", "25.00", 30), ("Corona fúnebre de lirios", "coronas", "250.00", 3),
]


class Command(BaseCommand):
    help = "Carga categorías y productos de ejemplo"

    def handle(self, *args, **opciones):
        if Producto.objects.exists():  # al escalar, las réplicas nuevas no vuelven a cargar datos
            self.stdout.write("[OK] El catálogo ya tiene datos; no se vuelve a cargar")
            return
        cats = {slug: Categoria.objects.get_or_create(slug=slug, defaults={"nombre": n})[0] for n, slug in CATEGORIAS}
        for nombre, cat, precio, stock in PRODUCTOS:
            Producto.objects.get_or_create(nombre=nombre, defaults={
                "categoria": cats[cat], "precio": precio, "stock": stock, "creado_por": "admin"})
        self.stdout.write(self.style.SUCCESS(f"[OK] {Categoria.objects.count()} categorías y {Producto.objects.count()} productos"))
