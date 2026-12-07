"""
Suite de testes da interface web MTV (`laboratorio`) do projeto LabCD.

Cobre o website público, autenticação por email ou username, redirecionamento
para os painéis por perfil (Admin, Colaborador, Cliente), criação de encomendas
e trabalhos via procedimentos armazenados, fluxo do colaborador, pedidos do
cliente com dentes FDI/STL, mensagens sincronizadas e páginas auxiliares.
"""

import shutil
import tempfile
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from laboratorio import models as m


class LaboratorioMtvTests(TestCase):
    """Testes funcionais das views e templates Django da app `laboratorio`."""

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
        """Prepara media temporária, clínica, médico, paciente e utilizadores Admin, Colaborador e Cliente."""
        self.media_dir = tempfile.mkdtemp(prefix="labcd_mtv_media_")
        self.addCleanup(shutil.rmtree, self.media_dir, True)
        override = override_settings(MEDIA_ROOT=self.media_dir)
        override.enable()
        self.addCleanup(override.disable)

        self.clinica = m.Clinica.objects.create(
            nome="Clínica MTV",
            nif="509111222",
            morada="Rua MTV, 10",
            telefone="232999888",
            email="mtv@clinica.pt",
        )
        self.medico = m.Medico.objects.create(
            nome="Dr. João MTV",
            especialidade="Prótese Fixa",
            contato="919888777",
            clinica=self.clinica,
        )
        self.paciente = m.Paciente.objects.create(
            nome="Paciente MTV",
            data_nascimento=date(1992, 6, 15),
            genero="Masculino",
            contato="929888777",
        )

        self.admin_user = User.objects.create_user(
            username="mtv_admin",
            email="mtv_admin@labcd.pt",
            password="secret123",
            is_staff=True,
            is_superuser=True,
        )
        m.PerfilUtilizador.objects.create(user=self.admin_user, tipo_utilizador="ADMIN")

        self.colab_user = User.objects.create_user(
            username="mtv_colab",
            email="mtv_colab@labcd.pt",
            password="secret123",
        )
        m.PerfilUtilizador.objects.create(
            user=self.colab_user,
            tipo_utilizador="COLABORADOR",
            is_rececionista=True,
        )

        self.cliente_user = User.objects.create_user(
            username="mtv_cliente",
            email="mtv_cliente@labcd.pt",
            password="secret123",
        )
        m.PerfilUtilizador.objects.create(
            user=self.cliente_user,
            tipo_utilizador="CLIENTE",
            is_rececionista=True,
            clinica=self.clinica,
            medico=self.medico,
        )

        self.tipo = m.TipoTrabalho.objects.get(designacao="Coroa Unitária")
        self.cor = m.Cor.objects.get(codigo="A1")
        self.material = m.Material.objects.get(designacao="Zircónia Translúcida")
        self.dente11 = m.Dente.objects.get(numero_fdi=11)
        self.dente12 = m.Dente.objects.get(numero_fdi=12)

    def test_website_login_email_username_and_dashboards(self):
        """Valida acesso ao website, login por email/username e abertura dos painéis por perfil."""
        self.assertEqual(self.client.get("/").status_code, 200)

        # Login por email (Admin)
        res_admin = self.client.post(
            "/login/",
            {"username": "mtv_admin@labcd.pt", "password": "secret123"},
            follow=True,
        )
        self.assertEqual(res_admin.status_code, 200)
        self.assertContains(res_admin, "Painel")

        # Login por username (Colaborador)
        self.client.logout()
        res_colab = self.client.post(
            "/login/",
            {"username": "mtv_colab", "password": "secret123"},
            follow=True,
        )
        self.assertEqual(res_colab.status_code, 200)
        self.assertEqual(self.client.get("/painel/colaborador/").status_code, 200)

        # Login Cliente
        self.client.logout()
        res_cli = self.client.post(
            "/login/",
            {"username": "mtv_cliente", "password": "secret123"},
            follow=True,
        )
        self.assertEqual(res_cli.status_code, 200)
        self.assertEqual(self.client.get("/painel/cliente/").status_code, 200)

    def test_encomendas_trabalhos_fluxo_completo_mtv(self):
        """Valida criação de encomenda, pesquisa, adição de trabalho, grupos FDI, notas, avanço e fluxo do colaborador."""
        self.client.force_login(self.admin_user)

        # Criar encomenda completa via view MTV
        res_enc = self.client.post(
            "/encomendas/nova/",
            {
                "medico": self.medico.pk,
                "paciente": self.paciente.pk,
                "data_prevista": (date.today() + timedelta(days=7)).isoformat(),
                "observacoes": "Teste MTV",
                "informacoes_clinicas": "Arcada superior",
                "tipo_trabalho": self.tipo.pk,
                "cor": self.cor.pk,
                "descricao_trabalho": "Coroa inicial MTV",
            },
            follow=True,
        )
        self.assertEqual(res_enc.status_code, 200)
        enc = m.Encomenda.objects.order_by("-id_encomenda").first()
        self.assertIsNotNone(enc)

        # Listagem e pesquisa ?q=
        res_list = self.client.get("/encomendas/?q=Paciente%20MTV")
        self.assertEqual(res_list.status_code, 200)
        self.assertContains(res_list, "Paciente MTV")

        # Adicionar 2.º trabalho via sp_adicionar_trabalho
        res_add = self.client.post(
            f"/encomendas/{enc.pk}/trabalhos/novo/",
            {
                "tipo_trabalho": self.tipo.pk,
                "cor": self.cor.pk,
                "material": "Zircónia",
                "descricao": "Segundo trabalho MTV",
            },
            follow=True,
        )
        self.assertEqual(res_add.status_code, 200)
        self.assertEqual(enc.trabalhos.count(), 2)
        trab = enc.trabalhos.order_by("-id_trabalho").first()

        # Detalhe do trabalho, criar grupo de dentes, nota, avançar etapa
        self.assertEqual(self.client.get(f"/trabalhos/{trab.pk}/").status_code, 200)
        res_grp = self.client.post(
            f"/trabalhos/{trab.pk}/grupos/",
            {
                "designacao": "Grupo MTV",
                "cor": self.cor.pk,
                "material": self.material.pk,
                "observacoes": "Superior",
                "dentes": [self.dente11.pk],
            },
            follow=True,
        )
        self.assertEqual(res_grp.status_code, 200)
        self.assertContains(res_grp, "11")

        res_nota = self.client.post(
            f"/trabalhos/{trab.pk}/notas/",
            {"conteudo": "Nota visível MTV", "visivel_cliente": "on"},
            follow=True,
        )
        self.assertEqual(res_nota.status_code, 200)
        self.assertEqual(m.NotaTrabalho.objects.filter(trabalho=trab).count(), 1)

        res_adv = self.client.post(f"/trabalhos/{trab.pk}/avancar/", follow=True)
        self.assertEqual(res_adv.status_code, 200)
        trab.refresh_from_db()
        self.assertEqual(trab.percentagem_conclusao, 25)

        # Fluxo colaborador: aceitar, assumir, finalizar-etapa
        self.client.force_login(self.colab_user)
        self.assertEqual(
            self.client.post(
                f"/trabalhos/{trab.pk}/aceitar/",
                {"data_limite": (date.today() + timedelta(days=5)).isoformat()},
                follow=True,
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/trabalhos/{trab.pk}/assumir/",
                {"etapa": "Desenho CAD"},
                follow=True,
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/trabalhos/{trab.pk}/finalizar-etapa/",
                {"acao": "passar", "novo_colaborador": self.admin_user.pk},
                follow=True,
            ).status_code,
            200,
        )
        trab.refresh_from_db()
        self.assertEqual(trab.colaborador_atual_id, self.admin_user.pk)

    def test_cliente_pedido_dentes_e_paginas_auxiliares(self):
        """Valida submissão de pedido pelo cliente (FDI + STL), mensagens sincronizadas com a API e páginas auxiliares."""
        self.client.force_login(self.cliente_user)
        res_ped = self.client.post(
            "/cliente/pedido/novo/",
            {
                "medico": self.medico.pk,
                "paciente": self.paciente.pk,
                "tipo_trabalho": self.tipo.pk,
                "cor": self.cor.pk,
                "descricao": "Pedido cliente com dentes FDI",
                "dentes": ["11", "12"],
                "stl": SimpleUploadedFile("cli_scan.stl", b"solid mtv\nendsolid\n"),
            },
            follow=True,
        )
        self.assertEqual(res_ped.status_code, 200)
        trab = m.Trabalho.objects.order_by("-id_trabalho").first()
        self.assertEqual(trab.estado, "Aguarda Aceitação")
        self.assertEqual(m.Ficheiro.objects.filter(trabalho=trab, formato="STL").count(), 1)

        # Mensagens MTV sincronizadas com MensagemPortal e /api/messages/
        res_msg = self.client.post("/mensagens/", {"mensagem": "Olá via MTV"}, follow=True)
        self.assertEqual(res_msg.status_code, 200)
        self.assertContains(res_msg, "Olá via MTV")
        self.assertEqual(m.MensagemPortal.objects.filter(texto="Olá via MTV").count(), 1)

        tok, _ = Token.objects.get_or_create(user=self.cliente_user)
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION=f"Token {tok.key}")
        api_msgs = api.get("/api/messages/")
        self.assertEqual(api_msgs.status_code, 200)
        self.assertTrue(any(item["texto"] == "Olá via MTV" for item in api_msgs.data))

        # Páginas auxiliares
        for url in ("/catalogo-stock/", "/ficheiros-stl/", "/notificacoes/", "/solicitacoes/", "/trabalhos/"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
