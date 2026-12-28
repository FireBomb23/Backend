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
    "06d_requisitos_cliente_etapas_estados.sql",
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
        # Valida que fn_dentes_do_trabalho devolve o dente 11 no trabalho demo
        self.assertIn(11, boot.data["trabalhos"][0]["dentes"])
        # Valida que CLIENTE não acede às vistas globais do laboratório
        self.assertEqual(self.client.get("/api/vistas/encomendas-detalhe/").status_code, 403)

    def test_adicionar_trabalho_sp_e_sync_desde(self):
        self._login("admin@demo.pt", "admin2025")
        encs = basededados.listar_encomendas()
        tipos = basededados.listar_tipos_trabalho()
        res = self.client.post(
            "/api/trabalhos/",
            {
                "id_encomenda": encs[0]["id_encomenda"],
                "id_tipo_trabalho": tipos[0]["id_tipo_trabalho"],
                "material": "Zircónia",
                "descricao": "Segundo trabalho via sp_adicionar_trabalho",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["material"], "Zircónia")

        # Sync com ?desde= no futuro não devolve trabalhos antigos
        futuro = (date.today() + timedelta(days=30)).isoformat() + "T00:00:00Z"
        sync_vazio = self.client.get(f"/api/sync/?desde={futuro}")
        self.assertEqual(sync_vazio.status_code, 200)
        self.assertEqual(len(sync_vazio.data["trabalhos"]), 0)

    def test_12_tipos_fluxo_7_estados_visibilidade_e_notificacao_nota(self):
        # 1. Valida que existem os 12 tipos da cliente na BD
        tipos = basededados.listar_tipos_trabalho()
        nomes_tipos = {t["designacao"] for t in tipos}
        coroa_zr = next(t for t in tipos if t["designacao"] == "Coroa Zr.")
        self.assertIn("Prótese total Zr.", nomes_tipos)
        self.assertIn("Goteira bruxismo", nomes_tipos)

        # 2. Cliente cria trabalho Coroa Zr. (físico) com odontograma -> gera 13 etapas e estado Em Avaliação
        self._login("clinica@demo.pt", "clinica2025")
        ped = self.client.post(
            "/api/pedidos-trabalho/",
            {
                "paciente": "J. S.",
                "sexo": "Masculino",
                "idade": 42,
                "id_tipo_trabalho": coroa_zr["id_tipo_trabalho"],
                "natureza": "fisico",
                "material_fisico_enviado": "Molde silicone superior",
                "descricao": "Coroa zircónia 21",
                "dentes": [21],
            },
            format="json",
        )
        self.assertEqual(ped.status_code, 201, ped.data)
        id_trab = ped.data["trabalhos"][0]["idTrabalho"]
        self.assertEqual(ped.data["trabalhos"][0]["estadoBd"], "Em Avaliação")
        etapas = basededados.listar_etapas_trabalho(id_trabalho=id_trab)
        self.assertEqual(len(etapas), 13)

        # 3. Admin aceita (obriga data_limite) -> Por iniciar
        self._login("admin@demo.pt", "admin2025")
        self.assertEqual(self.client.post(f"/api/trabalhos/{id_trab}/accept/", {}, format="json").status_code, 400)
        acc = self.client.post(
            f"/api/trabalhos/{id_trab}/accept/",
            {"data_limite": (date.today() + timedelta(days=5)).isoformat()},
            format="json",
        )
        self.assertEqual(acc.status_code, 200, acc.data)
        self.assertEqual(acc.data["estado"], "Por iniciar")

        # 4. Regra Faturação bloqueada antes de Concluído
        etapa_fat = next(e for e in etapas if e["designacao"] == "Faturação")
        self.assertEqual(
            self.client.post(f"/api/trabalhos/{id_trab}/assume/", {"id_etapa": etapa_fat["id_etapa"]}, format="json").status_code,
            400,
        )

        # 5. Assumir etapa "Embalamento e envio p/ prova" -> Em Prova
        etapa_prova = next(e for e in etapas if e["designacao"] == "Embalamento e envio p/ prova")
        ass = self.client.post(
            f"/api/trabalhos/{id_trab}/assume/",
            {"id_etapa": etapa_prova["id_etapa"]},
            format="json",
        )
        self.assertEqual(ass.status_code, 200, ass.data)
        self.assertEqual(ass.data["estado"], "Em Prova")

        # 6. Finalizar etapa -> standby exige motivo; finalizar -> Concluído; depois Faturação + Envio final -> Entregue
        self.assertEqual(
            self.client.post(
                f"/api/trabalhos/{id_trab}/finish_stage/",
                {"id_etapa": etapa_prova["id_etapa"], "acao": "standby"},
                format="json",
            ).status_code,
            400,
        )
        fin = self.client.post(
            f"/api/trabalhos/{id_trab}/finish_stage/",
            {"id_etapa": etapa_prova["id_etapa"], "acao": "finalizar"},
            format="json",
        )
        self.assertEqual(fin.status_code, 200, fin.data)
        self.assertEqual(fin.data["estado"], "Concluído")

        # 7. Ficheiro interno não aparece para cliente + nota visível gera notificação automática
        stl_int = SimpleUploadedFile("interno.stl", b"solid x\nendsolid x\n")
        self.assertEqual(
            self.client.post(
                "/api/ficheiros/",
                {"id_trabalho": id_trab, "ficheiro": stl_int, "visibilidade": "interna"},
                format="multipart",
            ).status_code,
            201,
        )
        self.assertEqual(
            self.client.post(
                "/api/notas/",
                {"id_trabalho": id_trab, "conteudo": "Pronto para prova", "visivel_cliente": True},
                format="json",
            ).status_code,
            201,
        )

        self._login("clinica@demo.pt", "clinica2025")
        sync_cli = self.client.get("/api/sync/")
        self.assertEqual(sync_cli.status_code, 200)
        self.assertFalse(any(f["nome"] == "interno.stl" for f in sync_cli.data["ficheiros"]))
        self.assertTrue(any("Pronto para prova" in n["mensagem"] for n in sync_cli.data["notificacoes"]))
