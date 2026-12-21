"""
Testes de integração da API REST `lab` (SQL direto / PL/pgSQL via `basededados.py`, sem ORM).
"""

from datetime import date, timedelta
from pathlib import Path

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from rest_framework.test import APIClient

from lab import basededados

SQL_FILES = [
    "01a_tabelas_clinicas_pacientes_medicos.sql",
    "01b_tabelas_catalogos_dentes.sql",
    "01c_tabelas_encomendas_trabalhos.sql",
    "01d_tabelas_grupos_dentes.sql",
    "01e_tabelas_materiais_media.sql",
    "01f_tabelas_auditoria.sql",
    "02a_funcoes_pacientes_dentes.sql",
    "02b_funcoes_encomendas.sql",
    "02c_funcoes_producao.sql",
    "02d_funcoes_etapas_cancelamento.sql",
    "03a_trg_paciente_idade.sql",
    "03b_trg_encomenda_datas.sql",
    "03c_trg_encomenda_historico.sql",
    "03d_trg_encomenda_no_delete.sql",
    "04a_vw_producao_clinica.sql",
    "04b_vw_encomendas.sql",
    "04c_vw_producao_materiais.sql",
    "04d_vw_encomendas_atrasadas.sql",
    "05a_insercoes_tipos_trabalho.sql",
    "05b_insercoes_materiais.sql",
    "05c_insercoes_cores.sql",
    "05d_insercoes_dentes_fdi.sql",
    "06a_portal_auth_perfis_acesso.sql",
    "06b_portal_auth_notas_notificacoes.sql",
    "06c_portal_auth_solicitacoes_mensagens.sql",
]


class LabApiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        db_dir = Path(__file__).resolve().parents[2] / "database"
        with connection.cursor() as cur:
            for filename in SQL_FILES:
                cur.execute((db_dir / filename).read_text(encoding="utf-8"))

    def setUp(self):
        call_command("seed_demo")
        self.client = APIClient()

    def _login(self, email: str, password: str) -> str:
        res = self.client.post("/api/auth/login/", {"email": email, "password": password}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        token = res.data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        return token

    def test_auth_login_me_logout_and_omd(self):
        self._login("admin@demo.pt", "admin2025")
        me = self.client.get("/api/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["perfil"], "ADMIN")

        res_omd = self.client.post("/api/auth/omd-login/", {"omd": "OMD 10482", "pin": "4821"}, format="json")
        self.assertEqual(res_omd.status_code, 200)
        self.assertIn("token", res_omd.data)

        out = self.client.post("/api/auth/logout/")
        self.assertEqual(out.status_code, 200)

    def test_encomenda_completa_triggers_etapas_outbox_e_no_delete(self):
        self._login("admin@demo.pt", "admin2025")
        meds = basededados.listar_medicos()
        pacs = basededados.listar_pacientes()
        tipos = basededados.listar_tipos_trabalho()

        res = self.client.post(
            "/api/encomendas/",
            {
                "id_medico": meds[0]["id_medico"],
                "id_paciente": pacs[0]["id_paciente"],
                "data_prevista_entrega": (date.today() + timedelta(days=5)).isoformat(),
                "id_tipo_trabalho": tipos[0]["id_tipo_trabalho"],
                "descricao_trabalho": "Coroa teste ABD",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        id_enc = res.data["id_encomenda"]
        id_trab = res.data["id_trabalho"]

        # Marca encomenda como Concluída e valida que trg_encomenda_no_delete bloqueia eliminação
        self.client.patch(f"/api/encomendas/{id_enc}/", {"estado": "Concluída"}, format="json")
        del_res = self.client.delete(f"/api/encomendas/{id_enc}/")
        self.assertEqual(del_res.status_code, 400)

        # Cria etapa e testa PATCH /api/etapas/<id>/ (Padrão Outbox ADM Aula 10)
        etapa_res = self.client.post(
            "/api/etapas-trabalho/",
            {"id_trabalho": id_trab, "designacao": "Fresagem CAD/CAM", "ordem": 1},
            format="json",
        )
        self.assertEqual(etapa_res.status_code, 201)
        id_etapa = etapa_res.data["id_etapa"]

        patch_res = self.client.patch(f"/api/etapas/{id_etapa}/", {"estado": "concluida"}, format="json")
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.data["estado"], "Concluída")

    def test_sync_incremental_vistas_e_upload_stl_foto(self):
        self._login("tecnico@demo.pt", "tecnico2025")
        sync_res = self.client.get("/api/sync/")
        self.assertEqual(sync_res.status_code, 200)
        self.assertIn("servidor_agora", sync_res.data)
        self.assertIn("trabalhos", sync_res.data)
        self.assertIn("etapas", sync_res.data)

        vista_res = self.client.get("/api/vistas/encomendas-detalhe/")
        self.assertEqual(vista_res.status_code, 200)

        trabs = basededados.listar_trabalhos()
        id_trab = trabs[0]["id_trabalho"]
        stl = SimpleUploadedFile("modelo.stl", b"solid labcd\nendsolid labcd\n", content_type="application/octet-stream")
        up_stl = self.client.post("/api/ficheiros/", {"id_trabalho": id_trab, "ficheiro": stl}, format="multipart")
        self.assertEqual(up_stl.status_code, 201)

        foto = SimpleUploadedFile("clinica.jpg", b"\xff\xd8\xff\xe0testjpg", content_type="image/jpeg")
        up_foto = self.client.post("/api/fotografias/", {"id_trabalho": id_trab, "ficheiro": foto}, format="multipart")
        self.assertEqual(up_foto.status_code, 201)

    def test_seed_demo_idempotent_e_bootstrap(self):
        before = len(basededados.listar_clinicas())
        call_command("seed_demo")
        self.assertEqual(len(basededados.listar_clinicas()), before)

        self._login("clinica@demo.pt", "clinica2025")
        boot = self.client.get("/api/bootstrap/")
        self.assertEqual(boot.status_code, 200)
        self.assertIn("trabalhos", boot.data)
        self.assertIn("clinicas", boot.data)
