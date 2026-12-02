"""
O que é: Views da interface web clássica (`laboratorio`) servida com templates Django (HTML).
Para a defesa: Implementa os painéis de Admin, Colaborador e Cliente, o fluxo de produção (aceitar, assumir, avançar etapas, standby) e chamadas transacionais às stored procedures e vistas SQL do PostgreSQL.
"""

import os

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.files.storage import FileSystemStorage
from django.db import DatabaseError, connection, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, ListView

from . import forms as f
from . import models as m


# ---------------------------------------------------------------- helpers
def dictfetchall(cur):
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


# Executa SQL direto (vistas e funções da BD) devolvendo dicionários prontos para os templates.
def query(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return dictfetchall(cur)


# Limpa o stacktrace/CONTEXT de erros vindos de triggers/procedures PostgreSQL antes de os mostrar ao utilizador.
def bd_erro(request, exc):
    msg = str(exc).split("\nCONTEXT")[0].replace("ERROR:", "").strip()
    messages.error(request, msg)


def _get_perfil(user):
    if user.is_superuser:
        return "ADMIN", True, None
    perfil = getattr(user, "perfil", None)
    if perfil:
        return perfil.tipo_utilizador, perfil.is_rececionista, perfil
    return "CLIENTE", False, None


# ----------------------------------------------------------- autenticação
# Autentica por username ou email (fallback) e redireciona para o painel correspondente ao perfil.
def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        ident = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        user = authenticate(request, username=ident, password=password)
        if user is None and ident:
            matched = User.objects.filter(email__iexact=ident).first()
            if matched:
                user = authenticate(request, username=matched.username, password=password)
        if user:
            login(request, user)
            return redirect("dashboard")
        messages.error(request, "Utilizador ou palavra-passe incorretos.")
    return render(request, "laboratorio/login.html")


def logout_view(request):
    logout(request)
    return redirect("login")


def website(request):
    return render(request, "laboratorio/website.html")


@login_required
def trabalho_list(request):
    trabalhos = m.Trabalho.objects.select_related(
        "encomenda", "encomenda__paciente", "encomenda__medico", "encomenda__medico__clinica", "tipo_trabalho"
    ).all()
    tipo, _, perfil = _get_perfil(request.user)
    if tipo == "CLIENTE" and perfil and perfil.clinica_id:
        trabalhos = trabalhos.filter(encomenda__medico__clinica_id=perfil.clinica_id)
    estado = (request.GET.get("estado") or "").strip()
    if estado:
        trabalhos = trabalhos.filter(estado=estado)
    return render(request, "laboratorio/trabalho_list.html", {"trabalhos": trabalhos, "estado": estado})


@login_required
def catalogo_stock(request):
    return render(request, "laboratorio/catalogo_stock.html", {"tipos": m.TipoTrabalho.objects.all(), "materiais": m.Material.objects.all()})


@login_required
def ficheiros_stl(request):
    return render(request, "laboratorio/ficheiros_stl.html", {"ficheiros": m.Ficheiro.objects.select_related("trabalho", "trabalho__tipo_trabalho").filter(formato__iexact="STL")})


@login_required
def notificacoes(request):
    return render(request, "laboratorio/notificacoes.html", {"notificacoes": m.Notificacao.objects.filter(user=request.user)})


@login_required
def solicitacoes(request):
    tipo, _, perfil = _get_perfil(request.user)
    sol_trabalhos = m.Trabalho.objects.filter(estado__in=["Standby", "Cancelado"]).select_related(
        "encomenda", "encomenda__paciente", "tipo_trabalho"
    )
    sol_portal = m.SolicitacaoTrabalho.objects.select_related(
        "trabalho", "trabalho__encomenda__paciente", "medico"
    ).all()
    if tipo == "CLIENTE" and perfil and perfil.clinica_id:
        sol_trabalhos = sol_trabalhos.filter(encomenda__medico__clinica_id=perfil.clinica_id)
        sol_portal = sol_portal.filter(trabalho__encomenda__medico__clinica_id=perfil.clinica_id)
    return render(
        request,
        "laboratorio/solicitacoes.html",
        {"solicitacoes": sol_trabalhos, "solicitacoes_portal": sol_portal},
    )


@login_required
def mensagens(request):
    tipo, _, perfil = _get_perfil(request.user)
    if request.method == "POST":
        texto = (request.POST.get("mensagem") or request.POST.get("texto") or "").strip()
        if texto:
            autor_nome = (
                perfil.clinica.nome
                if (tipo == "CLIENTE" and perfil and perfil.clinica)
                else (request.user.get_full_name().strip() or request.user.username)
            )
            m.MensagemPortal.objects.create(
                autor=request.user,
                autor_nome=autor_nome[:160],
                texto=texto,
                clinica=perfil.clinica if (tipo == "CLIENTE" and perfil and perfil.clinica) else None,
            )
            messages.success(request, "Mensagem enviada.")
        return redirect("mensagens")

    qs = m.MensagemPortal.objects.select_related("trabalho", "clinica").all()
    if tipo == "CLIENTE" and perfil and perfil.clinica_id:
        qs = qs.filter(
            Q(clinica_id=perfil.clinica_id)
            | Q(trabalho__encomenda__medico__clinica_id=perfil.clinica_id)
            | (Q(clinica__isnull=True) & Q(trabalho__isnull=True))
        )
    return render(request, "laboratorio/mensagens.html", {"mensagens": qs})


# -------------------------------------------------------------- dashboards
# Painel principal: redireciona colaboradores/clientes para o seu painel e carrega KPIs via vistas SQL para o admin.
@login_required
def dashboard(request):
    tipo, _, _ = _get_perfil(request.user)
    if tipo == "COLABORADOR":
        return redirect("dashboard_colaborador")
    elif tipo == "CLIENTE":
        return redirect("dashboard_cliente")

    ctx = {
        "por_estado": query("SELECT estado, COUNT(*) AS total FROM encomendas GROUP BY estado ORDER BY 1"),
        "atrasadas": query("SELECT * FROM vw_encomendas_atrasadas LIMIT 10"),
        "em_curso": query("SELECT p.*, fn_dentes_do_trabalho(p.id_trabalho) AS dentes "
                          "FROM vw_trabalhos_producao p WHERE p.estado = 'Em Curso' "
                          "ORDER BY p.id_trabalho LIMIT 10"),
        "clinicas": query("SELECT * FROM vw_producao_por_clinica ORDER BY total_encomendas DESC"),
        "pendentes_aceitacao": m.Trabalho.objects.filter(aceite=False).select_related("encomenda", "tipo_trabalho"),
    }
    return render(request, "laboratorio/dashboard.html", ctx)


@login_required
def dashboard_colaborador(request):
    tipo, is_rececionista, _ = _get_perfil(request.user)
    pendentes = (
        m.Trabalho.objects.filter(aceite=False).select_related("encomenda", "tipo_trabalho")
        if (is_rececionista or tipo == "ADMIN") else []
    )
    disponiveis = (
        m.Trabalho.objects.filter(aceite=True)
        .exclude(estado__in=["Concluído", "Cancelado"])
        .select_related("encomenda", "tipo_trabalho", "colaborador_atual")
    )
    realizados = m.Trabalho.objects.filter(estado="Concluído").select_related("encomenda", "tipo_trabalho")[:15]
    colaboradores = User.objects.filter(perfil__tipo_utilizador__in=["COLABORADOR", "ADMIN"])

    return render(request, "laboratorio/dashboard_colaborador.html", {
        "is_rececionista": is_rececionista or tipo == "ADMIN",
        "pendentes": pendentes,
        "disponiveis": disponiveis,
        "realizados": realizados,
        "colaboradores": colaboradores,
    })


@login_required
def dashboard_cliente(request):
    _, _, perfil = _get_perfil(request.user)
    if perfil and perfil.clinica:
        trabalhos = m.Trabalho.objects.filter(
            encomenda__medico__clinica=perfil.clinica
        ).select_related("encomenda", "tipo_trabalho", "cor")
    else:
        trabalhos = m.Trabalho.objects.all().select_related("encomenda", "tipo_trabalho", "cor")

    notificacoes = m.Notificacao.objects.filter(user=request.user, lida=False)
    return render(request, "laboratorio/dashboard_cliente.html", {
        "trabalhos": trabalhos,
        "notificacoes": notificacoes,
        "pacientes": m.Paciente.objects.all(),
        "medicos": (
            m.Medico.objects.filter(clinica=perfil.clinica)
            if (perfil and perfil.clinica) else m.Medico.objects.all()
        ),
        "tipos": m.TipoTrabalho.objects.all(),
        "cores": m.Cor.objects.all(),
        "dentes": m.Dente.objects.all(),
    })


# -------------------------------------------- fluxo de trabalho / perfis
# Só administradores ou rececionistas podem validar pedidos de clientes e definir a data limite de entrega.
@login_required
@require_POST
def trabalho_aceitar(request, pk):
    tipo, is_rececionista, _ = _get_perfil(request.user)
    if not (is_rececionista or tipo == "ADMIN"):
        messages.error(request, "Apenas administradores ou rececionistas podem aceitar trabalhos.")
        return redirect("dashboard")

    t = get_object_or_404(m.Trabalho, pk=pk)
    t.aceite = True
    t.data_limite = request.POST.get("data_limite") or None
    t.estado = "Pendente"
    t.save()
    messages.success(request, f"Trabalho #{t.pk} aceite com data limite {t.data_limite}.")
    return redirect(request.META.get("HTTP_REFERER", "dashboard_colaborador"))


@login_required
@require_POST
def trabalho_assumir(request, pk):
    t = get_object_or_404(m.Trabalho, pk=pk)
    etapa_nome = request.POST.get("etapa")
    t.colaborador_atual = request.user
    t.estado = "Em Curso"
    t.save()

    prox_ordem = (t.etapas.count() or 0) + 1
    m.EtapaTrabalho.objects.create(
        designacao=etapa_nome,
        ordem=prox_ordem,
        estado="Em Curso",
        data_inicio=timezone.now(),
        trabalho=t,
        colaborador=request.user,
    )
    messages.success(request, f"Assumiste o trabalho #{t.pk} na etapa '{etapa_nome}'.")
    return redirect("trabalho_detail", pk=pk)


# Avança o estado da etapa atual (passar a outro técnico, concluir a 100% ou colocar em Standby com justificação obrigatória).
@login_required
@require_POST
def trabalho_finalizar_etapa(request, pk):
    t = get_object_or_404(m.Trabalho, pk=pk)
    acao = request.POST.get("acao")

    etapa_atual = t.etapas.filter(estado="Em Curso").last()
    if etapa_atual:
        etapa_atual.estado = "Concluída"
        etapa_atual.data_fim = timezone.now()
        etapa_atual.save()

    if acao == "passar":
        novo_id = request.POST.get("novo_colaborador") or None
        t.colaborador_atual_id = novo_id
        t.estado = "Em Curso"
        messages.success(request, "Etapa concluída e trabalho encaminhado.")
    elif acao == "finalizar":
        t.estado = "Concluído"
        t.percentagem_conclusao = 100
        t.data_conclusao = timezone.now().date()
        t.colaborador_atual = None
        messages.success(request, f"Trabalho #{t.pk} finalizado com sucesso!")
    elif acao == "standby":
        justificacao = request.POST.get("justificacao", "").strip()
        if not justificacao:
            messages.error(request, "É obrigatório indicar uma justificação para colocar em Standby.")
            return redirect("trabalho_detail", pk=pk)
        t.estado = "Standby"
        t.motivo_standby = justificacao
        messages.warning(request, f"Trabalho #{t.pk} colocado em Standby.")

    t.save()
    return redirect("dashboard_colaborador")


@login_required
@require_POST
def nota_create(request, pk):
    t = get_object_or_404(m.Trabalho, pk=pk)
    conteudo = request.POST.get("conteudo")
    visivel = request.POST.get("visivel_cliente") == "on"
    m.NotaTrabalho.objects.create(trabalho=t, autor=request.user, conteudo=conteudo, visivel_cliente=visivel)

    if visivel:
        perfis_cli = m.PerfilUtilizador.objects.filter(tipo_utilizador="CLIENTE", clinica=t.encomenda.medico.clinica)
        for p in perfis_cli:
            m.Notificacao.objects.create(
                user=p.user,
                trabalho=t,
                mensagem=f"Nova nota no Trabalho #{t.pk}: {conteudo[:60]}...",
            )
    messages.success(request, "Nota adicionada.")
    return redirect("trabalho_detail", pk=pk)


@login_required
@require_POST
def nota_delete(request, pk):
    nota = get_object_or_404(m.NotaTrabalho, pk=pk, autor=request.user)
    trabalho_id = nota.trabalho_id
    nota.delete()
    messages.success(request, "Nota eliminada.")
    return redirect("trabalho_detail", pk=trabalho_id)


# Cria pedido de cliente numa transação atómica usando `sp_criar_encomenda_completa` e `sp_associar_dentes`, deixando-o a aguardar aceitação.
@login_required
@require_POST
def cliente_pedido_create(request):
    medico_id = request.POST.get("medico")
    paciente_id = request.POST.get("paciente")
    tipo_id = request.POST.get("tipo_trabalho")
    cor_id = request.POST.get("cor") or None
    descricao = request.POST.get("descricao")
    dentes_fdi = [int(x) for x in request.POST.getlist("dentes")]

    try:
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("CALL sp_criar_encomenda_completa(%s, %s, NULL, %s, '', %s, %s, %s)",
                        [medico_id, paciente_id, descricao, tipo_id, cor_id, descricao])
            cur.execute("SELECT currval(pg_get_serial_sequence('trabalhos', 'id_trabalho'))")
            trab_id = cur.fetchone()[0]

            cur.execute("UPDATE trabalhos SET aceite = FALSE, estado = 'Aguarda Aceitação' WHERE id_trabalho = %s", [trab_id])

            if dentes_fdi:
                g = m.GrupoDentes.objects.create(designacao="Odontograma Cliente", trabalho_id=trab_id, cor_id=cor_id)
                cur.execute("CALL sp_associar_dentes(%s, %s::INTEGER[])", [g.pk, dentes_fdi])

            if "foto" in request.FILES:
                fs = FileSystemStorage(location=os.path.join(settings.MEDIA_ROOT, "fotografias"),
                                       base_url=f"{settings.MEDIA_URL}fotografias/")
                fn = fs.save(request.FILES["foto"].name, request.FILES["foto"])
                m.Fotografia.objects.create(caminho=fs.url(fn), data_upload=timezone.now(), trabalho_id=trab_id)

            if "stl" in request.FILES:
                fs = FileSystemStorage(location=os.path.join(settings.MEDIA_ROOT, "ficheiros"),
                                       base_url=f"{settings.MEDIA_URL}ficheiros/")
                fn = fs.save(request.FILES["stl"].name, request.FILES["stl"])
                m.Ficheiro.objects.create(nome=request.FILES["stl"].name, formato="STL", caminho=fs.url(fn), trabalho_id=trab_id)

        messages.success(request, "Pedido submetido com sucesso! Aguarda aceitação pelo laboratório.")
    except DatabaseError as exc:
        bd_erro(request, exc)

    return redirect("dashboard_cliente")


@login_required
def notificacao_ler(request, pk):
    n = get_object_or_404(m.Notificacao, pk=pk, user=request.user)
    n.lida = True
    n.save()
    return redirect("trabalho_detail", pk=n.trabalho_id) if n.trabalho_id else redirect("dashboard_cliente")


# ------------------------------------------------------ CRUD simples (CBV)
class _Crud:
    template_name = "laboratorio/form.html"

    def get_context_data(self, **kw):
        ctx = super().get_context_data(**kw)
        ctx["titulo"] = self.titulo
        return ctx


class ClinicaList(ListView):
    model = m.Clinica
    template_name = "laboratorio/lista_simples.html"
    extra_context = {"titulo": "Clínicas", "campos": ["nome", "nif", "telefone"],
                     "novo": "clinica_nova"}


class ClinicaCreate(_Crud, CreateView):
    model, form_class, titulo, success_url = m.Clinica, f.ClinicaForm, "Nova clínica", "/clinicas/"


class MedicoList(ListView):
    model = m.Medico
    template_name = "laboratorio/lista_simples.html"
    extra_context = {"titulo": "Médicos", "campos": ["nome", "especialidade", "clinica"],
                     "novo": "medico_novo"}


class MedicoCreate(_Crud, CreateView):
    model, form_class, titulo, success_url = m.Medico, f.MedicoForm, "Novo médico", "/medicos/"


class PacienteList(ListView):
    model = m.Paciente
    template_name = "laboratorio/lista_simples.html"
    extra_context = {"titulo": "Pacientes", "campos": ["nome", "data_nascimento", "idade"],
                     "novo": "paciente_novo"}


class PacienteCreate(_Crud, CreateView):
    model, form_class, titulo, success_url = m.Paciente, f.PacienteForm, "Novo paciente", "/pacientes/"


class MaterialList(ListView):
    model = m.Material
    template_name = "laboratorio/lista_simples.html"
    extra_context = {"titulo": "Materiais", "campos": ["designacao", "unidade_medida", "lote"],
                     "novo": "material_novo"}


class MaterialCreate(_Crud, CreateView):
    model = m.Material
    fields = ["designacao", "unidade_medida", "lote", "descricao"]
    titulo = "Novo material"
    success_url = "/materiais/"


@login_required
def utilizador_list(request):
    perfis = m.PerfilUtilizador.objects.select_related("user", "clinica").all()
    return render(request, "laboratorio/utilizador_list.html", {"perfis": perfis})


@login_required
def utilizador_create(request):
    if request.method == "POST":
        u = User.objects.create_user(
            username=request.POST.get("username"),
            email=request.POST.get("email"),
            password=request.POST.get("password"),
        )
        tipo = request.POST.get("tipo_utilizador")
        if tipo == "ADMIN":
            u.is_staff = True
            u.is_superuser = True
            u.save()
        m.PerfilUtilizador.objects.create(
            user=u,
            tipo_utilizador=tipo,
            is_rececionista=request.POST.get("is_rececionista") == "on",
            clinica_id=request.POST.get("clinica") or None,
        )
        messages.success(request, f"Utilizador '{u.username}' criado.")
        return redirect("utilizador_list")
    return render(request, "laboratorio/utilizador_form.html", {"clinicas": m.Clinica.objects.all()})


# -------------------------------------------------------------- encomendas
@login_required
def encomenda_list(request):
    qs = query("SELECT * FROM vw_encomendas_resumo ORDER BY id_encomenda DESC")
    estado, q = request.GET.get("estado", ""), request.GET.get("q", "").lower()
    if estado:
        qs = [e for e in qs if e["estado"] == estado]
    if q:
        qs = [
            e
            for e in qs
            if q in (e.get("paciente") or "").lower() or q in (e.get("medico") or "").lower()
        ]
    return render(request, "laboratorio/encomenda_list.html",
                  {"encomendas": qs, "estados": [e[0] for e in m.ESTADOS_ENCOMENDA],
                   "estado": estado, "q": request.GET.get("q", "")})


@login_required
def encomenda_detail(request, pk):
    enc = get_object_or_404(m.Encomenda.objects.select_related("medico", "paciente"), pk=pk)
    resumo = query("SELECT * FROM vw_encomendas_resumo WHERE id_encomenda=%s", [pk])[0]
    return render(request, "laboratorio/encomenda_detail.html", {
        "e": enc, "resumo": resumo,
        "trabalhos": enc.trabalhos.select_related("tipo_trabalho", "cor"),
        "etapas": enc.etapas.all(), "historico": enc.historico.all(),
        "cancelar_form": f.CancelarForm()})


@login_required
def encomenda_create(request):
    form = f.EncomendaNovaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            with transaction.atomic(), connection.cursor() as cur:
                cur.execute("CALL sp_criar_encomenda_completa(%s, %s, %s, %s, %s, %s, %s, %s)",
                            [d["medico"].pk, d["paciente"].pk, d["data_prevista"], d["observacoes"],
                             d["informacoes_clinicas"], d["tipo_trabalho"].pk,
                             d["cor"].pk if d["cor"] else None, d["descricao_trabalho"]])
                cur.execute("SELECT currval(pg_get_serial_sequence('encomendas', 'id_encomenda'))")
                novo_id = cur.fetchone()[0]
            messages.success(request, f"Encomenda #{novo_id} criada.")
            return redirect("encomenda_detail", pk=novo_id)
        except DatabaseError as exc:
            bd_erro(request, exc)
    return render(request, "laboratorio/form.html", {"form": form, "titulo": "Nova encomenda"})


@login_required
def encomenda_update(request, pk):
    obj = get_object_or_404(m.Encomenda, pk=pk)
    form = f.EncomendaEditarForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                form.save()
            messages.success(request, "Encomenda atualizada.")
            return redirect("encomenda_detail", pk=pk)
        except DatabaseError as exc:
            bd_erro(request, exc)
    return render(request, "laboratorio/form.html", {"form": form, "titulo": f"Editar {obj}"})


# Invoca a stored procedure `sp_cancelar_encomenda` dentro de uma transação atómica com motivo obrigatório.
@login_required
@require_POST
def encomenda_cancelar(request, pk):
    form = f.CancelarForm(request.POST)
    if form.is_valid():
        try:
            with transaction.atomic(), connection.cursor() as cur:
                cur.execute("CALL sp_cancelar_encomenda(%s, %s)", [pk, form.cleaned_data["motivo"]])
            messages.success(request, "Encomenda cancelada.")
        except DatabaseError as exc:
            bd_erro(request, exc)
    return redirect("encomenda_detail", pk=pk)


@login_required
@require_POST
def encomenda_apagar(request, pk):
    try:
        with transaction.atomic():
            m.Encomenda.objects.filter(pk=pk).delete()
        messages.success(request, "Encomenda apagada.")
        return redirect("encomenda_list")
    except DatabaseError as exc:
        bd_erro(request, exc)
        return redirect("encomenda_detail", pk=pk)


# ---------------------------------------------------------------- trabalhos
@login_required
def trabalho_create(request, pk):
    enc = get_object_or_404(m.Encomenda, pk=pk)
    form = f.TrabalhoNovoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            with transaction.atomic(), connection.cursor() as cur:
                cur.execute("CALL sp_adicionar_trabalho(%s, %s, %s, %s, %s, NULL)",
                            [pk, d["tipo_trabalho"].pk, d["cor"].pk if d["cor"] else None,
                             d["material"], d["descricao"]])
                novo = cur.fetchone()[0]
            messages.success(request, f"Trabalho #{novo} adicionado.")
            return redirect("trabalho_detail", pk=novo)
        except DatabaseError as exc:
            bd_erro(request, exc)
    return render(request, "laboratorio/form.html",
                  {"form": form, "titulo": f"Novo trabalho na encomenda #{enc.pk}"})


@login_required
def trabalho_detail(request, pk):
    t = get_object_or_404(m.Trabalho.objects.select_related("tipo_trabalho", "cor", "encomenda"), pk=pk)
    tipo, _, _ = _get_perfil(request.user)
    notas = t.notas.filter(visivel_cliente=True) if tipo == "CLIENTE" else t.notas.all()
    return render(request, "laboratorio/trabalho_detail.html", {
        "t": t, "etapas": t.etapas.all(),
        "grupos": t.grupos_dentes.prefetch_related("dentes"),
        "materiais": query("SELECT * FROM vw_materiais_por_trabalho WHERE id_trabalho=%s", [pk]),
        "dentes_txt": query("SELECT fn_dentes_do_trabalho(%s) AS d", [pk])[0]["d"],
        "ficheiros": t.ficheiros.all(), "fotografias": t.fotografias.all(),
        "notas": notas, "tipo_utilizador": tipo,
        "material_form": f.TrabalhoMaterialForm(), "grupo_form": f.GrupoDentesForm(),
        "upload_form": f.UploadForm()})


# Chama `sp_avancar_etapa_trabalho` na BD para progredir o trabalho e recalcular a percentagem de conclusão.
@login_required
@require_POST
def trabalho_avancar(request, pk):
    try:
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("CALL sp_avancar_etapa_trabalho(%s)", [pk])
        messages.success(request, "Etapa avançada.")
    except DatabaseError as exc:
        bd_erro(request, exc)
    return redirect("trabalho_detail", pk=pk)


@login_required
@require_POST
def grupo_create(request, pk):
    form = f.GrupoDentesForm(request.POST)
    if form.is_valid():
        d = form.cleaned_data
        try:
            with transaction.atomic():
                g = m.GrupoDentes.objects.create(
                    designacao=d["designacao"], observacoes=d["observacoes"],
                    trabalho_id=pk, cor=d["cor"], material=d["material"])
                with connection.cursor() as cur:
                    cur.execute("CALL sp_associar_dentes(%s, %s::INTEGER[])",
                                [g.pk, [x.numero_fdi for x in d["dentes"]]])
            messages.success(request, "Grupo de dentes criado.")
        except DatabaseError as exc:
            bd_erro(request, exc)
    else:
        messages.error(request, "Dados inválidos no grupo de dentes.")
    return redirect("trabalho_detail", pk=pk)


@login_required
@require_POST
def material_add(request, pk):
    form = f.TrabalhoMaterialForm(request.POST)
    if form.is_valid():
        try:
            with transaction.atomic():
                obj = form.save(commit=False)
                obj.trabalho_id = pk
                obj.save()
            messages.success(request, "Material associado.")
        except DatabaseError as exc:
            bd_erro(request, exc)
    return redirect("trabalho_detail", pk=pk)


def _guardar_upload(request, pk, pasta):
    form = f.UploadForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, "Ficheiro inválido.")
        return None
    up = form.cleaned_data["ficheiro"]
    fs = FileSystemStorage(location=os.path.join(settings.MEDIA_ROOT, pasta),
                           base_url=f"{settings.MEDIA_URL}{pasta}/")
    nome = fs.save(up.name, up)
    return up.name, fs.url(nome)


@login_required
@require_POST
def ficheiro_upload(request, pk):
    r = _guardar_upload(request, pk, "ficheiros")
    if r:
        nome, url = r
        m.Ficheiro.objects.create(nome=nome, formato=nome.rsplit(".", 1)[-1][:10],
                                  caminho=url, trabalho_id=pk)
        messages.success(request, "Ficheiro carregado.")
    return redirect("trabalho_detail", pk=pk)


@login_required
@require_POST
def fotografia_upload(request, pk):
    r = _guardar_upload(request, pk, "fotografias")
    if r:
        m.Fotografia.objects.create(caminho=r[1], data_upload=timezone.now(), trabalho_id=pk)
        messages.success(request, "Fotografia carregada.")
    return redirect("trabalho_detail", pk=pk)
