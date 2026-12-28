"""
Views web da app `laboratorio` (ABD Aulas 6 e 7):
Funções puras (sem Class-Based ORM views nem `.objects.` de domínio),
usando `forms.Form` e `lab.basededados` (procedimentos, funções e vistas PostgreSQL).
"""

from __future__ import annotations

from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError
from django.shortcuts import redirect, render

from lab import basededados, permissions as perms
from .forms import ClinicaForm, EncomendaForm, MaterialForm, MedicoForm, PacienteForm, UtilizadorForm

User = get_user_model()


def _exigir_lab(request):
    if not perms.is_lab_user(request.user):
        messages.error(request, "Sem permissão para aceder a esta área.")
        return redirect("dashboard_cliente")
    return None


def _exigir_admin(request):
    if not perms.is_admin(request.user):
        messages.error(request, "Acesso reservado a administradores.")
        return redirect("dashboard_cliente" if perms.is_cliente(request.user) else "dashboard")
    return None


def website(request):
    return render(
        request,
        "laboratorio/website.html",
        {
            "tipos": basededados.listar_tipos_trabalho(),
            "materiais": basededados.listar_materiais(),
        },
    )


def login_view(request):
    if request.method == "POST":
        ident = (request.POST.get("username") or request.POST.get("email") or "").strip()
        pwd = request.POST.get("password") or ""
        username = ident
        if "@" in ident:
            u = User.objects.filter(email__iexact=ident).first()
            if u:
                username = u.username
        user = authenticate(request, username=username, password=pwd)
        if user:
            login(request, user)
            if perms.is_cliente(user):
                return redirect("dashboard_cliente")
            if perms.is_colaborador(user):
                return redirect("dashboard_colaborador")
            return redirect("dashboard")
        messages.error(request, "Credenciais inválidas.")
    return render(request, "laboratorio/login.html")


def logout_view(request):
    logout(request)
    return redirect("home")


@login_required
def dashboard(request):
    negado = _exigir_lab(request)
    if negado:
        return negado
    return render(
        request,
        "laboratorio/dashboard.html",
        {
            "encomendas": basededados.listar_encomendas()[:10],
            "trabalhos": basededados.listar_trabalhos()[:10],
            "atrasadas": basededados.listar_vista("vw_encomendas_atrasadas"),
            "producao_clinicas": basededados.listar_vista("vw_producao_por_clinica"),
        },
    )


@login_required
def dashboard_colaborador(request):
    negado = _exigir_lab(request)
    if negado:
        return negado
    return render(
        request,
        "laboratorio/dashboard_colaborador.html",
        {
            "trabalhos": basededados.listar_trabalhos(),
            "etapas": basededados.listar_etapas_trabalho(),
        },
    )


@login_required
def dashboard_cliente(request):
    cid = perms.clinica_do_utilizador(request.user)
    return render(
        request,
        "laboratorio/dashboard_cliente.html",
        {
            "encomendas": basededados.listar_encomendas(id_clinica=cid),
            "trabalhos": basededados.listar_trabalhos(id_clinica=cid),
            "notificacoes": basededados.listar_notificacoes(user_id=request.user.id),
        },
    )


@login_required
def clinica_list(request):
    negado = _exigir_lab(request)
    if negado:
        return negado
    return render(
        request,
        "laboratorio/lista_simples.html",
        {
            "titulo": "Clínicas",
            "novo": "clinica_nova",
            "campos": ["nome", "nif", "telefone", "email"],
            "object_list": basededados.listar_clinicas(),
        },
    )


@login_required
def clinica_create(request):
    negado = _exigir_lab(request)
    if negado:
        return negado
    form = ClinicaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            basededados.inserir_clinica(**form.cleaned_data)
            return redirect("clinica_list")
        except DatabaseError as exc:
            messages.error(request, basededados.extract_pg_error(exc))
    return render(request, "laboratorio/form.html", {"titulo": "Nova Clínica", "form": form})


@login_required
def medico_list(request):
    negado = _exigir_lab(request)
    if negado:
        return negado
    return render(
        request,
        "laboratorio/lista_simples.html",
        {
            "titulo": "Médicos",
            "novo": "medico_novo",
            "campos": ["nome", "especialidade", "clinica_nome", "contato"],
            "object_list": basededados.listar_medicos(),
        },
    )


@login_required
def medico_create(request):
    negado = _exigir_lab(request)
    if negado:
        return negado
    form = MedicoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        basededados.inserir_medico(
            nome=d["nome"],
            id_clinica=int(d["id_clinica"]),
            especialidade=d.get("especialidade") or "",
            contato=d.get("contato") or "",
        )
        return redirect("medico_list")
    return render(request, "laboratorio/form.html", {"titulo": "Novo Médico", "form": form})


@login_required
def paciente_list(request):
    negado = _exigir_lab(request)
    if negado:
        return negado
    return render(
        request,
        "laboratorio/lista_simples.html",
        {
            "titulo": "Pacientes",
            "novo": "paciente_novo",
            "campos": ["nome", "data_nascimento", "idade", "genero", "contato"],
            "object_list": basededados.listar_pacientes(),
        },
    )


@login_required
def paciente_create(request):
    negado = _exigir_lab(request)
    if negado:
        return negado
    form = PacienteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        basededados.inserir_paciente(**form.cleaned_data)
        return redirect("paciente_list")
    return render(request, "laboratorio/form.html", {"titulo": "Novo Paciente", "form": form})


@login_required
def material_list(request):
    negado = _exigir_lab(request)
    if negado:
        return negado
    return render(
        request,
        "laboratorio/lista_simples.html",
        {
            "titulo": "Materiais",
            "novo": "material_novo",
            "campos": ["designacao", "unidade_medida", "lote", "descricao"],
            "object_list": basededados.listar_materiais(),
        },
    )


@login_required
def material_create(request):
    negado = _exigir_lab(request)
    if negado:
        return negado
    form = MaterialForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        basededados.inserir_material(**form.cleaned_data)
        return redirect("material_list")
    return render(request, "laboratorio/form.html", {"titulo": "Novo Material", "form": form})


@login_required
def encomenda_list(request):
    cid = perms.clinica_do_utilizador(request.user) if perms.is_cliente(request.user) else None
    q = (request.GET.get("q") or "").strip() or None
    estado = (request.GET.get("estado") or "").strip() or None
    return render(
        request,
        "laboratorio/encomenda_list.html",
        {"encomendas": basededados.listar_encomendas(id_clinica=cid, estado=estado, q=q), "q": q or ""},
    )


@login_required
def encomenda_create(request):
    form = EncomendaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            id_enc, _ = basededados.criar_encomenda_completa(
                id_medico=int(d["id_medico"]),
                id_paciente=int(d["id_paciente"]),
                data_prevista=d.get("data_prevista_entrega") or (date.today() + timedelta(days=7)),
                obs=d.get("observacoes"),
                info_clinica=d.get("informacoes_clinicas"),
                id_tipo_trabalho=int(d["id_tipo_trabalho"]),
                id_cor=int(d["id_cor"]) if d.get("id_cor") else None,
                desc_trabalho=d.get("descricao_trabalho"),
            )
            return redirect("encomenda_detail", pk=id_enc)
        except DatabaseError as exc:
            messages.error(request, basededados.extract_pg_error(exc))
    return render(request, "laboratorio/form.html", {"titulo": "Nova Encomenda", "form": form})


@login_required
def encomenda_detail(request, pk: int):
    enc = basededados.obter_encomenda(pk)
    if not enc:
        return redirect("encomenda_list")
    if perms.is_cliente(request.user) and enc["id_clinica"] != perms.clinica_do_utilizador(request.user):
        messages.error(request, "Sem permissão para consultar esta encomenda.")
        return redirect("dashboard_cliente")
    return render(
        request,
        "laboratorio/encomenda_detail.html",
        {
            "encomenda": enc,
            "trabalhos": basededados.listar_trabalhos(id_encomenda=pk),
            "historico": basededados.listar_historico(id_encomenda=pk),
        },
    )


@login_required
def encomenda_cancelar(request, pk: int):
    negado = _exigir_lab(request)
    if negado:
        return negado
    if request.method == "POST":
        motivo = (request.POST.get("motivo") or "Cancelado via portal").strip()
        try:
            basededados.cancelar_encomenda(pk, motivo)
            messages.success(request, "Encomenda cancelada.")
        except DatabaseError as exc:
            messages.error(request, basededados.extract_pg_error(exc))
    return redirect("encomenda_detail", pk=pk)


@login_required
def encomenda_apagar(request, pk: int):
    negado = _exigir_lab(request)
    if negado:
        return negado
    if request.method == "POST":
        try:
            basededados.apagar_encomenda(pk)
            return redirect("encomenda_list")
        except DatabaseError as exc:
            messages.error(request, basededados.extract_pg_error(exc))
    return redirect("encomenda_detail", pk=pk)


@login_required
def trabalho_list(request):
    cid = perms.clinica_do_utilizador(request.user) if perms.is_cliente(request.user) else None
    return render(
        request,
        "laboratorio/trabalho_list.html",
        {"trabalhos": basededados.listar_trabalhos(id_clinica=cid)},
    )


@login_required
def trabalho_detail(request, pk: int):
    trab = basededados.obter_trabalho(pk)
    if not trab:
        return redirect("trabalho_list")
    if perms.is_cliente(request.user) and trab["id_clinica"] != perms.clinica_do_utilizador(request.user):
        messages.error(request, "Sem permissão para consultar este trabalho.")
        return redirect("dashboard_cliente")
    return render(
        request,
        "laboratorio/trabalho_detail.html",
        {
            "trabalho": trab,
            "etapas": basededados.listar_etapas_trabalho(id_trabalho=pk),
            "dentes": basededados.listar_dentes_trabalho(pk),
            "notas": basededados.listar_notas(id_trabalho=pk, apenas_visiveis_cliente=perms.is_cliente(request.user)),
            "ficheiros": basededados.listar_ficheiros(id_trabalho=pk),
            "fotografias": basededados.listar_fotografias(id_trabalho=pk),
        },
    )


@login_required
def trabalho_avancar(request, pk: int):
    negado = _exigir_lab(request)
    if negado:
        return negado
    if request.method == "POST":
        try:
            basededados.avancar_etapa_trabalho(pk)
        except DatabaseError as exc:
            messages.error(request, basededados.extract_pg_error(exc))
    return redirect("trabalho_detail", pk=pk)


@login_required
def nota_create(request, pk: int):
    trab = basededados.obter_trabalho(pk)
    if not trab:
        return redirect("trabalho_list")
    if perms.is_cliente(request.user) and trab["id_clinica"] != perms.clinica_do_utilizador(request.user):
        messages.error(request, "Sem permissão para comentar este trabalho.")
        return redirect("dashboard_cliente")
    if request.method == "POST":
        conteudo = (request.POST.get("conteudo") or "").strip()
        if conteudo:
            visivel = True if perms.is_cliente(request.user) else bool(request.POST.get("visivel_cliente"))
            basededados.inserir_nota(pk, request.user.id, conteudo, visivel)
    return redirect("trabalho_detail", pk=pk)


@login_required
def utilizador_list(request):
    negado = _exigir_admin(request)
    if negado:
        return negado
    return render(request, "laboratorio/utilizador_list.html", {"perfis": basededados.listar_perfis()})


@login_required
def utilizador_create(request):
    negado = _exigir_admin(request)
    if negado:
        return negado
    form = UtilizadorForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        u = User.objects.create_user(
            username=d["username"],
            email=d["email"],
            password=d["password"],
            first_name=d.get("first_name", ""),
            last_name=d.get("last_name", ""),
            is_staff=(d["tipo_utilizador"] == "ADMIN"),
        )
        basededados.criar_ou_atualizar_perfil(
            u.id,
            d["tipo_utilizador"],
            id_clinica=int(d["id_clinica"]) if d.get("id_clinica") else None,
        )
        return redirect("utilizador_list")
    return render(request, "laboratorio/utilizador_form.html", {"form": form})


@login_required
def catalogo_stock(request):
    negado = _exigir_lab(request)
    if negado:
        return negado
    return render(
        request,
        "laboratorio/catalogo_stock.html",
        {"materiais": basededados.listar_materiais(), "tipos": basededados.listar_tipos_trabalho()},
    )


@login_required
def ficheiros_stl(request):
    cid = perms.clinica_do_utilizador(request.user) if perms.is_cliente(request.user) else None
    return render(
        request,
        "laboratorio/ficheiros_stl.html",
        {"ficheiros": basededados.listar_ficheiros(id_clinica=cid)},
    )


@login_required
def notificacoes(request):
    return render(
        request,
        "laboratorio/notificacoes.html",
        {"notificacoes": basededados.listar_notificacoes(user_id=request.user.id)},
    )


@login_required
def solicitacoes(request):
    cid = perms.clinica_do_utilizador(request.user) if perms.is_cliente(request.user) else None
    return render(
        request,
        "laboratorio/solicitacoes.html",
        {"solicitacoes": basededados.listar_solicitacoes(id_clinica=cid)},
    )


@login_required
def mensagens(request):
    cid = perms.clinica_do_utilizador(request.user) if perms.is_cliente(request.user) else None
    if request.method == "POST":
        texto = (request.POST.get("texto") or "").strip()
        if texto:
            basededados.inserir_mensagem(request.user.username, texto, autor_id=request.user.id, id_clinica=cid)
            return redirect("mensagens")
    return render(
        request,
        "laboratorio/mensagens.html",
        {"mensagens": basededados.listar_mensagens(id_clinica=cid)},
    )
