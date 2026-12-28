"""
Comando `python manage.py seed_demo` usando SQL direto (`lab.basededados`)
e procedimentos PL/pgSQL, sem modelos ORM de domínio (ABD).
"""

from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from lab import basededados


class Command(BaseCommand):
    help = "Popula utilizadores e dados de demonstração idempotentes na BD LabCD (via SQL/PL-pgSQL)."

    @transaction.atomic
    def handle(self, *args, **options):
        clinica = basededados.executar_select_um(
            "SELECT * FROM clinicas WHERE nif = %s;", ["501234567"]
        )
        if not clinica:
            clinica = basededados.inserir_clinica(
                nome="Clínica Sorriso do Atlântico",
                nif="501234567",
                morada="Rua do Mar, 24, Porto",
                telefone="220100200",
                email="clinica@demo.pt",
            )
        id_clinica = clinica["id_clinica"]

        medico_helena = basededados.executar_select_um(
            "SELECT * FROM medicos WHERE nome = %s AND id_clinica = %s;",
            ["Dra. Helena Duarte", id_clinica],
        )
        if not medico_helena:
            medico_helena = basededados.inserir_medico(
                nome="Dra. Helena Duarte",
                id_clinica=id_clinica,
                especialidade="Reabilitação oral e estética",
                contato="911222333",
            )
        basededados.executar_comando(
            """
            INSERT INTO medicos_acesso_omd (id_medico, numero_ordem, pin, ativo)
            VALUES (%s, 'OMD 10482', '4821', TRUE)
            ON CONFLICT (numero_ordem) DO NOTHING;
            """,
            [medico_helena["id_medico"]],
        )

        paciente = basededados.executar_select_um("SELECT * FROM pacientes WHERE nome = %s;", ["M. A."])
        if not paciente:
            paciente = basededados.inserir_paciente(
                nome="M. A.",
                data_nascimento=date(1988, 4, 12),
                genero="Feminino",
                contato="922333444",
            )

        # Utilizadores de demonstração (auth_user + perfil_utilizador)
        contas = [
            ("admin", "admin@demo.pt", "admin2025", "Catarina", "Domingos", True, "ADMIN", None, None),
            ("tecnico", "tecnico@demo.pt", "tecnico2025", "Rui", "Martins", False, "COLABORADOR", None, None),
            ("clinica", "clinica@demo.pt", "clinica2025", "Helena", "Duarte", False, "CLIENTE", id_clinica, medico_helena["id_medico"]),
        ]
        for uname, email, pwd, fname, lname, staff, tipo, cid, mid in contas:
            u, created = User.objects.get_or_create(
                username=uname,
                defaults={
                    "email": email,
                    "first_name": fname,
                    "last_name": lname,
                    "is_staff": staff,
                    "is_superuser": staff,
                },
            )
            if created:
                u.set_password(pwd)
                u.save(update_fields=["password"])
            basededados.criar_ou_atualizar_perfil(u.id, tipo, id_clinica=cid, id_medico=mid)

        # Encomenda + trabalho de demonstração via CALL sp_criar_encomenda_completa
        if not basededados.listar_encomendas():
            tipos = basededados.listar_tipos_trabalho()
            cores = basededados.listar_cores()
            if tipos:
                _, id_trab = basededados.criar_encomenda_completa(
                    id_medico=medico_helena["id_medico"],
                    id_paciente=paciente["id_paciente"],
                    data_prevista=date.today() + timedelta(days=10),
                    obs="Encomenda demo inicial",
                    info_clinica="Coroa zircónia dente 11",
                    id_tipo_trabalho=tipos[0]["id_tipo_trabalho"],
                    id_cor=cores[0]["id_cor"] if cores else None,
                    desc_trabalho="Coroa monolítica zircónia",
                )
                grupo = basededados.criar_grupo_dentes(id_trabalho=id_trab, designacao="Incisivo central")
                if grupo:
                    basededados.associar_dentes(grupo["id_grupo"], [11])

        self.stdout.write(self.style.SUCCESS("Seed demo LabCD concluído (SQL/PL-pgSQL)."))
