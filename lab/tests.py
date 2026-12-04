"""
Suite de testes da API REST (`lab`) integrada com o esquema PostgreSQL (01..07).

Cobre autenticação por token (username, email e registo), triggers de base de
dados (idade, datas e proteção contra eliminação), procedimentos armazenados
(encomenda completa, associação de dentes FDI, avanço de etapas, cancelamento),
upload/download de anexos, vistas analíticas, controlo de acessos (RBAC),
comando `seed_demo` e a ponte de compatibilidade com os portais Web e Mobile.
"""

import io
import re
import shutil
import tempfile
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from lab.models import (
    Clinica,
    ClinicaConfigPortal,
    ContactoPublico,
    Cor,
    Encomenda,
    Material,
    Medico,
    MedicoAcessoOmd,
    NewsletterSubscricao,
    NotaTrabalho,
    Notificacao,
    Paciente,
    PerfilUtilizador,
    TipoTrabalho,
    Trabalho,
    TrabalhoMaterial,
)


class LabApiTests(APITestCase):
    """Testes de integração da app `lab` sobre PostgreSQL."""

    @classmethod
    def setUpClass(cls):
        """Carrega os scripts SQL `01` a `07` na base de dados de teste."""
        db_dir = Path(settings.BASE_DIR).parent / "database"
        scripts = (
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
        )
        with connection.cursor() as cur:
            for filename in scripts:
                cur.execute((db_dir / filename).read_text(encoding="utf-8"))
        super().setUpClass()

    def setUp(self):
        """Cria diretório temporário de media, clínicas, médicos, paciente e clientes por perfil."""
        self.media_dir = tempfile.mkdtemp(prefix="labcd_lab_media_")
        self.addCleanup(shutil.rmtree, self.media_dir, True)
        override = override_settings(MEDIA_ROOT=self.media_dir)
        override.enable()
        self.addCleanup(override.disable)

        self.clinica1 = Clinica.objects.create(
            nome="Clínica Alfa",
            nif="500111222",
            morada="Rua Alfa, 1",
            telefone="232111222",
            email="alfa@clinica.pt",
        )
        self.clinica2 = Clinica.objects.create(
            nome="Clínica Beta",
            nif="500333444",
            morada="Rua Beta, 2",
            telefone="232333444",
            email="beta@clinica.pt",
        )
        self.medico1 = Medico.objects.create(
            nome="Dra. Marta Alfa",
            especialidade="Prótese Fixa",
            contato="910111222",
            clinica=self.clinica1,
        )
        self.medico2 = Medico.objects.create(
            nome="Dr. Bruno Beta",
            especialidade="Implantologia",
            contato="910333444",
            clinica=self.clinica2,
        )
        self.paciente1 = Paciente.objects.create(
            nome="Paciente Alfa",
            data_nascimento=date(1990, 5, 15),
            genero="Feminino",
            contato="920111222",
        )
        self.paciente1.refresh_from_db()

        self.admin_user = User.objects.create_user(
            username="admin_test",
            email="admin_test@labcd.pt",
            password="secret123",
            is_staff=True,
        )
        PerfilUtilizador.objects.create(user=self.admin_user, tipo_utilizador="ADMIN")

        self.colab_user = User.objects.create_user(
            username="colab_test",
            email="colab_test@labcd.pt",
            password="secret123",
        )
        PerfilUtilizador.objects.create(user=self.colab_user, tipo_utilizador="COLABORADOR")

        self.cli1_user = User.objects.create_user(
            username="cli1_test",
            email="cli1_test@labcd.pt",
            password="secret123",
        )
        PerfilUtilizador.objects.create(
            user=self.cli1_user,
            tipo_utilizador="CLIENTE",
            is_rececionista=True,
            clinica=self.clinica1,
            medico=self.medico1,
        )

        self.cli2_user = User.objects.create_user(
            username="cli2_test",
            email="cli2_test@labcd.pt",
            password="secret123",
        )
        PerfilUtilizador.objects.create(
            user=self.cli2_user,
            tipo_utilizador="CLIENTE",
            clinica=self.clinica2,
            medico=self.medico2,
        )

        self.tipo = TipoTrabalho.objects.get(designacao="Coroa Unitária")
        self.cor = Cor.objects.get(codigo="A1")
        self.material = Material.objects.get(designacao="Zircónia Translúcida")

        self.admin_client = self._auth_client("admin_test", "secret123")
        self.colab_client = self._auth_client("colab_test", "secret123")
        self.cli1_client = self._auth_client("cli1_test", "secret123")
        self.cli2_client = self._auth_client("cli2_test", "secret123")

    def _auth_client(self, username: str, password: str) -> APIClient:
        """Autentica um utilizador via API e devolve um `APIClient` com o respetivo token."""
        client = APIClient()
        res = client.post("/api/auth/login/", {"username": username, "password": password}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        client.credentials(HTTP_AUTHORIZATION=f"Token {res.data['token']}")
        return client

    def test_auth_login_email_me_logout_and_register(self):
        """Valida registo por admin, bloqueio a colaborador, login por email, `/me/` e logout."""
        reg = self.admin_client.post(
            "/api/auth/register/",
            {
                "username": "novo_tecnico",
                "password": "password123",
                "email": "novo@labcd.pt",
                "tipo_utilizador": "COLABORADOR",
            },
            format="json",
        )
        self.assertEqual(reg.status_code, 201, reg.data)
        self.assertEqual(reg.data["perfil"]["tipo_utilizador"], "COLABORADOR")

        # Colaborador não pode registar utilizadores
        forbidden = self.colab_client.post(
            "/api/auth/register/",
            {"username": "x", "password": "password123", "tipo_utilizador": "COLABORADOR"},
            format="json",
        )
        self.assertEqual(forbidden.status_code, 403)

        anon = APIClient()
        res_email = anon.post(
            "/api/auth/login/",
            {"email": "novo@labcd.pt", "password": "password123"},
            format="json",
        )
        self.assertEqual(res_email.status_code, 200)
        anon.credentials(HTTP_AUTHORIZATION=f"Token {res_email.data['token']}")

        me = anon.get("/api/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["perfil"]["tipo_utilizador"], "COLABORADOR")

        out = anon.post("/api/auth/logout/")
        self.assertEqual(out.status_code, 204)
        self.assertEqual(anon.get("/api/auth/me/").status_code, 401)

    def test_clinica_medico_paciente_trigger_idade(self):
        """Valida criação de clínica/médico/paciente e cálculo automático da idade via trigger."""
        res_cli = self.admin_client.post(
            "/api/clinicas/",
            {"nome": "Clínica Gama", "nif": "500555666", "morada": "Rua Gama", "email": "gama@clinica.pt"},
            format="json",
        )
        self.assertEqual(res_cli.status_code, 201, res_cli.data)

        res_med = self.admin_client.post(
            "/api/medicos/",
            {"nome": "Dr. Gama", "especialidade": "Endodontia", "id_clinica": res_cli.data["id_clinica"]},
            format="json",
        )
        self.assertEqual(res_med.status_code, 201, res_med.data)

        res_pac = self.admin_client.post(
            "/api/pacientes/",
            {"nome": "Paciente Trigger", "data_nascimento": "1995-03-20", "genero": "Masculino"},
            format="json",
        )
        self.assertEqual(res_pac.status_code, 201, res_pac.data)
        self.assertIsNotNone(res_pac.data["idade"])

    def test_encomenda_completa_triggers_dentes_etapas_e_delete_protegido(self):
        """Valida criação completa, histórico, bloqueio de datas/dentes repetidos, etapas e proteção de DELETE."""
        res_enc = self.cli1_client.post(
            "/api/encomendas/criar-completa/",
            {
                "id_medico": self.medico1.id_medico,
                "id_paciente": self.paciente1.id_paciente,
                "data_prevista_entrega": (date.today() + timedelta(days=7)).isoformat(),
                "observacoes": "Urgente",
                "informacoes_clinicas": "Scan STL anexo",
                "id_tipo_trabalho": self.tipo.id_tipo_trabalho,
                "id_cor": self.cor.id_cor,
                "descricao_trabalho": "Coroa unitária 11",
            },
            format="json",
        )
        self.assertEqual(res_enc.status_code, 201, res_enc.data)
        enc_id = res_enc.data["encomenda"]["id_encomenda"]
        trab_id = res_enc.data["trabalho"]["id_trabalho"]
        self.assertEqual(len(res_enc.data["etapas_encomenda"]), 3)
        self.assertEqual(len(res_enc.data["etapas_trabalho"]), 4)

        hist = self.cli1_client.get(f"/api/encomendas/{enc_id}/historico/")
        self.assertEqual(hist.status_code, 200)
        self.assertEqual(hist.data[0]["tipo_alteracao"], "CRIAÇÃO")

        # Trigger trg_encomenda_datas deve devolver HTTP 400
        bad_date = self.cli1_client.post(
            "/api/encomendas/",
            {
                "id_medico": self.medico1.id_medico,
                "id_paciente": self.paciente1.id_paciente,
                "data_prevista_entrega": (date.today() - timedelta(days=2)).isoformat(),
            },
            format="json",
        )
        self.assertEqual(bad_date.status_code, 400)

        # Associar dentes FDI e impedir repetição no mesmo trabalho
        grp1 = self.colab_client.post(
            "/api/grupos-dentes/",
            {"designacao": "Grupo A", "id_trabalho": trab_id, "id_material": self.material.id_material},
            format="json",
        )
        self.assertEqual(grp1.status_code, 201, grp1.data)

        assoc1 = self.colab_client.post(
            f"/api/grupos-dentes/{grp1.data['id_grupo']}/associar-dentes/",
            {"numeros_fdi": [11, 12]},
            format="json",
        )
        self.assertEqual(assoc1.status_code, 200, assoc1.data)

        dentes = self.cli1_client.get(f"/api/trabalhos/{trab_id}/dentes/")
        self.assertEqual(dentes.status_code, 200)
        self.assertEqual(dentes.data["dentes"], "11, 12")

        grp2 = self.colab_client.post(
            "/api/grupos-dentes/",
            {"designacao": "Grupo B", "id_trabalho": trab_id},
            format="json",
        )
        dup = self.colab_client.post(
            f"/api/grupos-dentes/{grp2.data['id_grupo']}/associar-dentes/",
            {"numeros_fdi": [11]},
            format="json",
        )
        self.assertEqual(dup.status_code, 400)

        # Fluxo de trabalho: aceitar, standby, retomar, atribuir, progresso, avancar-etapa x4
        self.assertEqual(
            self.colab_client.post(f"/api/trabalhos/{trab_id}/aceitar/", {"data_limite": (date.today() + timedelta(days=5)).isoformat()}, format="json").status_code,
            200,
        )
        st = self.colab_client.post(f"/api/trabalhos/{trab_id}/standby/", {"motivo_standby": "Aguardar scan"}, format="json")
        self.assertEqual(st.status_code, 200)
        self.assertEqual(st.data["estado"], "Standby")

        ret = self.colab_client.post(f"/api/trabalhos/{trab_id}/retomar/")
        self.assertEqual(ret.status_code, 200)
        self.assertEqual(ret.data["estado"], "Em Curso")
        self.assertIsNone(ret.data["motivo_standby"])

        atr = self.colab_client.post(
            f"/api/trabalhos/{trab_id}/atribuir/",
            {"colaborador_atual_id": self.colab_user.id},
            format="json",
        )
        self.assertEqual(atr.status_code, 200)
        self.assertEqual(atr.data["colaborador_atual_id"], self.colab_user.id)

        prog = self.colab_client.post(f"/api/trabalhos/{trab_id}/progresso/", {"percentagem": 20}, format="json")
        self.assertEqual(prog.status_code, 200)
        self.assertEqual(prog.data["percentagem_conclusao"], 20)

        for expected_pct in (25, 50, 75, 100):
            adv = self.colab_client.post(f"/api/trabalhos/{trab_id}/avancar-etapa/")
            self.assertEqual(adv.status_code, 200, adv.data)
            self.assertEqual(adv.data["trabalho"]["percentagem_conclusao"], expected_pct)

        self.assertEqual(adv.data["trabalho"]["estado"], "Concluído")
        self.assertEqual(adv.data["encomenda_estado"], "Concluída")

        # Trigger trg_encomenda_no_delete deve bloquear DELETE devolvendo HTTP 400
        del_res = self.admin_client.delete(f"/api/encomendas/{enc_id}/")
        self.assertEqual(del_res.status_code, 400)

    def test_cancelar_encomenda(self):
        """Valida que cancelar uma encomenda altera o estado da encomenda e dos seus trabalhos."""
        enc = self.admin_client.post(
            "/api/encomendas/criar-completa/",
            {
                "id_medico": self.medico1.id_medico,
                "id_paciente": self.paciente1.id_paciente,
                "data_prevista_entrega": (date.today() + timedelta(days=4)).isoformat(),
                "id_tipo_trabalho": self.tipo.id_tipo_trabalho,
                "descricao_trabalho": "Trabalho a cancelar",
            },
            format="json",
        ).data
        enc_id = enc["encomenda"]["id_encomenda"]
        trab_id = enc["trabalho"]["id_trabalho"]

        cancel = self.colab_client.post(
            f"/api/encomendas/{enc_id}/cancelar/",
            {"motivo": "Pedido anulado pela clínica"},
            format="json",
        )
        self.assertEqual(cancel.status_code, 200, cancel.data)
        self.assertEqual(cancel.data["estado"], "Cancelada")
        self.assertEqual(Trabalho.objects.get(pk=trab_id).estado, "Cancelado")

    def test_upload_download_ficheiros_e_fotografias(self):
        """Valida upload e download autenticado de ficheiros STL e fotografias clínicas."""
        enc = self.admin_client.post(
            "/api/encomendas/criar-completa/",
            {
                "id_medico": self.medico1.id_medico,
                "id_paciente": self.paciente1.id_paciente,
                "data_prevista_entrega": (date.today() + timedelta(days=3)).isoformat(),
                "id_tipo_trabalho": self.tipo.id_tipo_trabalho,
                "descricao_trabalho": "Com anexos",
            },
            format="json",
        ).data
        trab_id = enc["trabalho"]["id_trabalho"]

        up_file = self.cli1_client.post(
            "/api/ficheiros/",
            {"id_trabalho": trab_id, "file": SimpleUploadedFile("modelo.stl", b"solid test\nendsolid\n")},
            format="multipart",
        )
        self.assertEqual(up_file.status_code, 201, up_file.data)
        self.assertEqual(up_file.data["formato"], "stl")
        dl_file = self.cli1_client.get(f"/api/ficheiros/{up_file.data['id_ficheiro']}/download/")
        self.assertEqual(dl_file.status_code, 200)
        self.assertIn(b"solid test", b"".join(dl_file.streaming_content))
        self.assertTrue(dl_file.closed)

        up_photo = self.cli1_client.post(
            "/api/fotografias/",
            {"id_trabalho": trab_id, "file": SimpleUploadedFile("boca.jpg", b"\xff\xd8\xff\xe0")},
            format="multipart",
        )
        self.assertEqual(up_photo.status_code, 201, up_photo.data)
        dl_photo = self.cli1_client.get(f"/api/fotografias/{up_photo.data['id_fotografia']}/download/")
        self.assertEqual(dl_photo.status_code, 200)
        self.assertEqual(b"".join(dl_photo.streaming_content), b"\xff\xd8\xff\xe0")
        self.assertTrue(dl_photo.closed)

    def test_notas_notificacoes_vistas_dashboard_e_rbac(self):
        """Valida visibilidade de notas, leitura de notificações, isolamento entre clínicas e acesso às vistas."""
        enc1 = self.admin_client.post(
            "/api/encomendas/criar-completa/",
            {
                "id_medico": self.medico1.id_medico,
                "id_paciente": self.paciente1.id_paciente,
                "data_prevista_entrega": (date.today() + timedelta(days=6)).isoformat(),
                "id_tipo_trabalho": self.tipo.id_tipo_trabalho,
                "id_cor": self.cor.id_cor,
                "descricao_trabalho": "Trabalho Clínica Alfa",
            },
            format="json",
        ).data
        trab1_id = enc1["trabalho"]["id_trabalho"]
        enc1_id = enc1["encomenda"]["id_encomenda"]

        enc2 = self.admin_client.post(
            "/api/encomendas/criar-completa/",
            {
                "id_medico": self.medico2.id_medico,
                "id_paciente": self.paciente1.id_paciente,
                "data_prevista_entrega": (date.today() + timedelta(days=6)).isoformat(),
                "id_tipo_trabalho": self.tipo.id_tipo_trabalho,
                "descricao_trabalho": "Trabalho Clínica Beta",
            },
            format="json",
        ).data
        enc2_id = enc2["encomenda"]["id_encomenda"]

        TrabalhoMaterial.objects.create(
            trabalho_id=trab1_id,
            material=self.material,
            quantidade="5.00",
        )

        # Nota interna vs nota visível
        NotaTrabalho.objects.create(
            trabalho_id=trab1_id,
            autor=self.colab_user,
            conteudo="Nota interna",
            visivel_cliente=False,
        )
        NotaTrabalho.objects.create(
            trabalho_id=trab1_id,
            autor=self.colab_user,
            conteudo="Nota para clínica",
            visivel_cliente=True,
        )

        notas_cli1 = self.cli1_client.get("/api/notas/")
        self.assertEqual(notas_cli1.status_code, 200)
        self.assertEqual(len(notas_cli1.data), 1)
        self.assertEqual(notas_cli1.data[0]["conteudo"], "Nota para clínica")

        notas_colab = self.colab_client.get("/api/notas/")
        self.assertEqual(len(notas_colab.data), 2)

        # Notificações + marcar como lida
        notif = Notificacao.objects.create(
            user=self.cli1_user,
            trabalho_id=trab1_id,
            mensagem="Trabalho pronto",
        )
        ler = self.cli1_client.post(f"/api/notificacoes/{notif.id_notificacao}/ler/")
        self.assertEqual(ler.status_code, 200)
        self.assertTrue(ler.data["lida"])

        # RBAC entre clínicas
        self.assertEqual(self.cli2_client.get(f"/api/encomendas/{enc1_id}/").status_code, 404)
        self.assertEqual(self.cli1_client.get(f"/api/encomendas/{enc2_id}/").status_code, 404)

        # Vistas + Dashboard
        for url in (
            "/api/vistas/encomendas-detalhe/",
            "/api/vistas/trabalhos-producao/",
            "/api/vistas/encomendas-atrasadas/",
            "/api/vistas/encomendas-resumo/",
            f"/api/vistas/materiais-por-trabalho/?id_trabalho={trab1_id}",
            "/api/dashboard/",
        ):
            r = self.cli1_client.get(url)
            self.assertEqual(r.status_code, 200, url)

        self.assertEqual(len(self.cli1_client.get("/api/vistas/encomendas-detalhe/").data), 1)
        self.assertEqual(self.cli1_client.get("/api/vistas/producao-por-clinica/").status_code, 403)
        self.assertEqual(self.colab_client.get("/api/vistas/producao-por-clinica/").status_code, 200)

    def test_seed_demo_idempotent(self):
        """Valida que correr `seed_demo` duas vezes não duplica registos na base de dados."""
        out1 = io.StringIO()
        out2 = io.StringIO()
        call_command("seed_demo", stdout=out1)
        counts_1 = (
            Clinica.objects.count(),
            Medico.objects.count(),
            Encomenda.objects.count(),
            Trabalho.objects.count(),
        )
        call_command("seed_demo", stdout=out2)
        counts_2 = (
            Clinica.objects.count(),
            Medico.objects.count(),
            Encomenda.objects.count(),
            Trabalho.objects.count(),
            ClinicaConfigPortal.objects.count(),
            MedicoAcessoOmd.objects.count(),
        )
        self.assertEqual(
            counts_1 + (ClinicaConfigPortal.objects.count(), MedicoAcessoOmd.objects.count()),
            counts_2,
        )

    def test_web_and_mobile_portal_bridge(self):
        """Valida o fluxo completo da ponte Web/Mobile: login OMD, pedidos, STL, bootstrap, ações, mensagens e reset."""
        # 1. Login OMD
        MedicoAcessoOmd.objects.create(
            medico=self.medico1,
            numero_ordem="OMD 10482",
            pin="4821",
            ativo=True,
        )
        omd_client = APIClient()
        res_omd = omd_client.post("/api/auth/omd-login/", {"omd": "10482", "pin": "4821"}, format="json")
        self.assertEqual(res_omd.status_code, 200, res_omd.data)
        self.assertEqual(res_omd.data["user"]["utilizadorId"], str(self.clinica1.id_clinica))
        self.assertEqual(res_omd.data["user"]["papel"], "clinica")
        self.assertEqual(res_omd.data["user"]["medicoId"], str(self.medico1.id_medico))
        omd_client.credentials(HTTP_AUTHORIZATION=f"Token {res_omd.data['token']}")

        # 2. Criar pedido via /api/work-requests/ com dentes FDI, material, notas e upload STL em /api/files/
        prazo_iso = (date.today() + timedelta(days=7)).isoformat() + "T09:00:00Z"
        wr_res = omd_client.post(
            "/api/work-requests/",
            {
                "clinicaId": str(self.clinica1.id_clinica),
                "medicoId": str(self.medico1.id_medico),
                "paciente": "J. M.",
                "prazo": prazo_iso,
                "proximaConsulta": prazo_iso,
                "notas": "Margem subgengival 0.5mm",
                "itens": [
                    {
                        "tipoId": str(self.tipo.id_tipo_trabalho),
                        "dentes": ["11", "12"],
                        "material": "Zircónia translúcida",
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(wr_res.status_code, 201, wr_res.data)
        pedido_id = wr_res.data["id"]
        work_id = wr_res.data["trabalhos"][0]["id"]
        self.assertIsInstance(pedido_id, str)
        self.assertIsInstance(work_id, str)
        self.assertEqual(wr_res.data["estado"], "em_avaliacao")

        stl_res = omd_client.post(
            "/api/files/",
            {
                "trabalhoId": work_id,
                "nome": "scan.stl",
                "file": SimpleUploadedFile("scan.stl", b"solid portal\nendsolid\n"),
            },
            format="multipart",
        )
        self.assertEqual(stl_res.status_code, 201, stl_res.data)
        self.assertEqual(stl_res.data["trabalhoId"], work_id)

        # 3. Bootstrap para clínica vs staff
        boot_cli = omd_client.get("/api/bootstrap/")
        self.assertEqual(boot_cli.status_code, 200)
        for key in (
            "clinicas",
            "medicos",
            "colaboradores",
            "grupos",
            "etapas",
            "tipos",
            "pedidosTrabalho",
            "trabalhos",
            "materiais",
            "solicitacoes",
            "notificacoes",
            "notas",
            "mensagens",
            "ficheiros",
        ):
            self.assertIn(key, boot_cli.data)
        self.assertEqual(boot_cli.data["etapas"], [])
        self.assertEqual(boot_cli.data["colaboradores"], [])
        self.assertEqual(boot_cli.data["trabalhos"][0]["dentes"], ["11", "12"])
        self.assertEqual(boot_cli.data["trabalhos"][0]["etapaAtualId"], "")

        boot_lab = self.colab_client.get("/api/bootstrap/")
        self.assertEqual(boot_lab.status_code, 200)
        self.assertEqual(len(boot_lab.data["etapas"]), 4)
        self.assertGreaterEqual(len(boot_lab.data["colaboradores"]), 2)
        self.assertEqual(boot_lab.data["trabalhos"][0]["etapaAtualId"], "et-1")

        # 4. Aceitar e recusar pedidos
        acc = self.colab_client.post(f"/api/pedidos-trabalho/{pedido_id}/accept/")
        self.assertEqual(acc.status_code, 200, acc.data)
        self.assertEqual(acc.data["estado"], "aceite")

        wr2 = omd_client.post(
            "/api/work-requests/",
            {
                "medicoId": str(self.medico1.id_medico),
                "paciente": "Rejeitar",
                "prazo": prazo_iso,
                "itens": [{"tipoId": str(self.tipo.id_tipo_trabalho), "dentes": ["21"]}],
            },
            format="json",
        )
        self.assertEqual(wr2.status_code, 201)
        rej = self.colab_client.post(f"/api/pedidos-trabalho/{wr2.data['id']}/reject/")
        self.assertEqual(rej.status_code, 200)
        self.assertEqual(rej.data["estado"], "recusado")

        # 5. Ações de trabalho compatíveis com portal: assign, hold, resume, advance x4, deliver
        self.assertEqual(
            self.colab_client.post(
                f"/api/trabalhos/{work_id}/assign/",
                {"colaboradorId": str(self.colab_user.id)},
                format="json",
            ).status_code,
            200,
        )
        hold = self.colab_client.post(f"/api/trabalhos/{work_id}/hold/", {"motivo": "Aguardar cor"}, format="json")
        self.assertEqual(hold.status_code, 200)
        self.assertEqual(hold.data["estado"], "Standby")
        self.assertEqual(self.colab_client.post(f"/api/trabalhos/{work_id}/resume/").status_code, 200)
        for _ in range(4):
            self.assertEqual(
                self.colab_client.post(
                    f"/api/trabalhos/{work_id}/advance/",
                    {"atribuidoA": str(self.colab_user.id)},
                    format="json",
                ).status_code,
                200,
            )
        deliv = self.colab_client.post(f"/api/trabalhos/{work_id}/deliver/")
        self.assertEqual(deliv.status_code, 200)
        self.assertEqual(deliv.data["estado"], "Entregue")

        # 6. Solicitação de conserto e decisão
        sol = omd_client.post(
            "/api/solicitacoes/",
            {"trabalhoId": work_id, "tipo": "conserto", "motivo": "Ajuste oclusal"},
            format="json",
        )
        self.assertEqual(sol.status_code, 201, sol.data)
        dec = self.colab_client.post(
            f"/api/solicitacoes/{sol.data['id']}/decide/",
            {"aceite": True},
            format="json",
        )
        self.assertEqual(dec.status_code, 200)
        self.assertEqual(dec.data["estado"], "aceite")
        self.assertEqual(Trabalho.objects.get(pk=int(work_id)).estado, "Em Curso")

        # 7. Mensagens, notificações /read/ e PATCH /api/clinicas/{id}/
        msg_res = omd_client.post("/api/messages/", {"texto": "Bom dia laboratório", "trabalhoId": work_id}, format="json")
        self.assertEqual(msg_res.status_code, 201, msg_res.data)
        self.assertEqual(len(self.cli2_client.get("/api/mensagens/").data), 0)

        notif_id = Notificacao.objects.filter(user=self.cli1_user).first().id_notificacao
        read_res = omd_client.post(f"/api/notifications/{notif_id}/read/")
        self.assertEqual(read_res.status_code, 200)
        self.assertTrue(read_res.data["lida"])

        patch_cli = self.admin_client.patch(
            f"/api/clinicas/{self.clinica1.id_clinica}/",
            {"ativa": False},
            format="json",
        )
        self.assertEqual(patch_cli.status_code, 200)
        self.assertFalse(patch_cli.data["ativa"])

        # 8. Público & recuperação de palavra-passe
        anon = APIClient()
        self.assertEqual(
            anon.post(
                "/api/public/contact/",
                {"nome": "Dra. Ana", "email": "ana@clinica.pt", "assunto": "Orçamento", "mensagem": "Coroa"},
                format="json",
            ).status_code,
            201,
        )
        self.assertEqual(
            anon.post(
                "/api/public/newsletter/",
                {"email": "ana@clinica.pt", "consentimento": True},
                format="json",
            ).status_code,
            201,
        )
        self.assertEqual(ContactoPublico.objects.count(), 1)
        self.assertEqual(NewsletterSubscricao.objects.count(), 1)

        self.assertEqual(
            anon.post("/api/auth/password-reset/request/", {"email": "cli1_test@labcd.pt"}, format="json").status_code,
            200,
        )
        match = re.search(r"([A-F0-9]{6})", mail.outbox[-1].body)
        self.assertIsNotNone(match)
        self.assertEqual(
            anon.post(
                "/api/auth/password-reset/confirm/",
                {"email": "cli1_test@labcd.pt", "codigo": match.group(1), "password": "novaPassword123"},
                format="json",
            ).status_code,
            200,
        )
        self.assertEqual(
            anon.post("/api/auth/login/", {"email": "cli1_test@labcd.pt", "password": "novaPassword123"}, format="json").status_code,
            200,
        )
