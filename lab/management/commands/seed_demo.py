"""
O que é: Comando de gestão Django (`python manage.py seed_demo`) que cria dados iniciais de demonstração na base de dados.
Para a defesa: É idempotente (pode correr várias vezes no deploy sem duplicar registos) e cria clínica, médicos com acesso OMD+PIN, utilizadores de teste e uma encomenda demo usando os procedimentos SQL.
"""

from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from lab import db_procedures
from lab.models import (
    Clinica,
    ClinicaConfigPortal,
    Cor,
    GrupoDentes,
    Medico,
    MedicoAcessoOmd,
    NotaTrabalho,
    Notificacao,
    Paciente,
    PerfilUtilizador,
    TipoTrabalho,
    Trabalho,
)


# Comando registado no Django para popular o ambiente de demonstração de forma segura.
class Command(BaseCommand):
    help = "Popula utilizadores e dados de demonstração idempotentes (Web, Mobile e Admin) na BD LabCD."

    # Tudo corre numa única transação atómica: se falhar a meio, faz rollback completo.
    @transaction.atomic
    def handle(self, *args, **options):
        # Cria clínica e configuração do portal sem duplicar caso o NIF já exista.
        clinica, _ = Clinica.objects.get_or_create(
            nif="501234567",
            defaults={
                "nome": "Clínica Sorriso do Atlântico",
                "morada": "Rua do Mar, 24, Porto",
                "telefone": "220100200",
                "email": "clinica@demo.pt",
            },
        )
        ClinicaConfigPortal.objects.get_or_create(
            clinica=clinica,
            defaults={"ativa": True, "validada": True, "faturacao": "Mensal"},
        )

        medico_helena, _ = Medico.objects.get_or_create(
            nome="Dra. Helena Duarte",
            clinica=clinica,
            defaults={
                "especialidade": "Reabilitação oral e estética",
                "contato": "911222333",
            },
        )
        MedicoAcessoOmd.objects.get_or_create(
            medico=medico_helena,
            defaults={"numero_ordem": "OMD 10482", "pin": "4821", "ativo": True},
        )

        medico_miguel, _ = Medico.objects.get_or_create(
            nome="Dr. Miguel Reis",
            clinica=clinica,
            defaults={
                "especialidade": "Implantologia e cirurgia",
                "contato": "911444555",
            },
        )
        MedicoAcessoOmd.objects.get_or_create(
            medico=medico_miguel,
            defaults={"numero_ordem": "OMD 11730", "pin": "7302", "ativo": True},
        )

        paciente, created_pac = Paciente.objects.get_or_create(
            nome="M. A.",
            defaults={
                "data_nascimento": date(1988, 4, 12),
                "genero": "Feminino",
                "contato": "922333444",
            },
        )
        if created_pac:
            paciente.refresh_from_db(fields=["idade"])

        # Cria utilizadores demo para os três perfis (Admin, Colaborador/Técnico e Clínica/Cliente).
        admin_user, created_admin = User.objects.get_or_create(
            username="admin",
            defaults={
                "email": "admin@demo.pt",
                "first_name": "Catarina",
                "last_name": "Domingos",
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if created_admin:
            admin_user.set_password("admin2025")
            admin_user.save(update_fields=["password"])
        PerfilUtilizador.objects.get_or_create(
            user=admin_user,
            defaults={"tipo_utilizador": "ADMIN", "is_rececionista": False},
        )

        colab_user, created_colab = User.objects.get_or_create(
            username="tecnico",
            defaults={
                "email": "tecnico@demo.pt",
                "first_name": "Rui",
                "last_name": "Martins",
            },
        )
        if created_colab:
            colab_user.set_password("tecnico2025")
            colab_user.save(update_fields=["password"])
        PerfilUtilizador.objects.get_or_create(
            user=colab_user,
            defaults={"tipo_utilizador": "COLABORADOR", "is_rececionista": False},
        )

        cli_user, created_cli = User.objects.get_or_create(
            username="clinica",
            defaults={
                "email": "clinica@demo.pt",
                "first_name": "Clínica",
                "last_name": "Sorriso do Atlântico",
            },
        )
        if created_cli:
            cli_user.set_password("demo2025")
            cli_user.save(update_fields=["password"])
        PerfilUtilizador.objects.get_or_create(
            user=cli_user,
            defaults={
                "tipo_utilizador": "CLIENTE",
                "is_rececionista": True,
                "clinica": clinica,
                "medico": medico_helena,
            },
        )

        # Cria uma encomenda e trabalho inicial apenas se ainda não existir, recorrendo às stored procedures da BD.
        if not Trabalho.objects.filter(descricao="Coroa demo sobre dente 11").exists():
            tipo = TipoTrabalho.objects.order_by("id_tipo_trabalho").first()
            cor = Cor.objects.order_by("id_cor").first()
            if tipo is not None:
                enc_id, trab_id = db_procedures.criar_encomenda_completa(
                    id_medico=medico_helena.id_medico,
                    id_paciente=paciente.id_paciente,
                    data_prevista=date.today() + timedelta(days=7),
                    obs="Encomenda demo inicial",
                    info_clinica="Moldagem digital intraoral",
                    id_tipo_trabalho=tipo.id_tipo_trabalho,
                    id_cor=cor.id_cor if cor else None,
                    desc_trabalho="Coroa demo sobre dente 11",
                )
                trab = Trabalho.objects.get(pk=trab_id)
                trab.material = "Zircónia Translúcida"
                trab.aceite = True
                trab.colaborador_atual = colab_user
                trab.save(update_fields=["material", "aceite", "colaborador_atual"])

                trab.encomenda.estado = "Em Produção"
                trab.encomenda.save(update_fields=["estado"])

                grp = GrupoDentes.objects.create(designacao="Dentes selecionados", trabalho=trab, cor=cor)
                db_procedures.associar_dentes(grp.id_grupo, [11])

                NotaTrabalho.objects.create(
                    trabalho=trab,
                    autor=colab_user,
                    conteudo="Modelação validada e fresagem em curso.",
                    visivel_cliente=True,
                )
                Notificacao.objects.create(
                    user=cli_user,
                    trabalho=trab,
                    mensagem=f"Pedido PED-{enc_id:04d} aceite e em produção.",
                )

        self.stdout.write(self.style.SUCCESS("Seed demo LabCD aplicada com sucesso."))
