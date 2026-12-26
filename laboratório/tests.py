"""
Testes da interface web `laboratorio` (forms.Form + basededados.py, sem ORM).
"""

from pathlib import Path

from django.core.management import call_command
from django.db import connection
from django.test import TestCase

from lab.tests import SQL_FILES


class LaboratorioWebTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        db_dir = Path(__file__).resolve().parents[2] / "database"
        with connection.cursor() as cur:
            for filename in SQL_FILES:
                cur.execute((db_dir / filename).read_text(encoding="utf-8"))

    def setUp(self):
        call_command("seed_demo")

    def test_website_login_e_paineis(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        resp = self.client.post("/login/", {"username": "admin@demo.pt", "password": "admin2025"})
        self.assertEqual(resp.status_code, 302)
        for url in ("/painel/", "/encomendas/", "/trabalhos/", "/clinicas/", "/medicos/", "/pacientes/", "/materiais/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
