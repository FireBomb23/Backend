"""
Views da API REST (`lab`) usando exclusivamente `@api_view` + `serializers.Serializer`
+ `lab/basededados.py` (ABD Aula 12 — sem `ModelViewSet` nem modelos ORM).
"""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.core.files.storage import default_storage
from django.db import DatabaseError
from django.http import FileResponse, HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from . import basededados, permissions as perms
from .portal_bridge import _session_payload, _trabalho_portal
from .serializers import (
    ClinicaSerializer,
    EncomendaCompletaInputSerializer,
    MaterialSerializer,
    MedicoSerializer,
    NotaTrabalhoSerializer,
    PacienteSerializer,
)

User = get_user_model()
MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB


def _save_uploaded_file(uploaded_file, subdir: str) -> str:
    safe_name = os.path.basename(uploaded_file.name)
    rel_path = f"{subdir}/{timezone.now().strftime('%Y%m%d_%H%M%S')}_{safe_name}"
    saved = default_storage.save(rel_path, uploaded_file)
    return basededados.normalize_media_path(saved)


# ---------------------------------------------------------------------------
# Autenticação e Sessão
# ---------------------------------------------------------------------------

@api_view(["POST"])
@permission_classes([AllowAny])
def login_view(request):
    ident = (request.data.get("email") or request.data.get("username") or "").strip()
    password = request.data.get("password") or ""
    if not ident or not password:
        return Response({"detail": "Credenciais obrigatórias."}, status=status.HTTP_400_BAD_REQUEST)

    username = ident
    if "@" in ident:
        found = User.objects.filter(email__iexact=ident).first()
        if found:
            username = found.username

    user = authenticate(username=username, password=password)
    if not user:
        return Response({"detail": "Credenciais inválidas."}, status=status.HTTP_401_UNAUTHORIZED)

    token, _ = Token.objects.get_or_create(user=user)
    return Response(_session_payload(user, token.key))


@api_view(["POST", "DELETE"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    Token.objects.filter(user=request.user).delete()
    return Response({"detail": "Sessão terminada."})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def current_user_view(request):
    token, _ = Token.objects.get_or_create(user=request.user)
    return Response(_session_payload(request.user, token.key))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def register_view(request):
    if not perms.is_admin(request.user):
        return Response({"detail": "Apenas administradores podem registar utilizadores."}, status=403)
    username = (request.data.get("username") or "").strip()
    email = (request.data.get("email") or "").strip()
    password = request.data.get("password") or ""
    tipo = (request.data.get("tipo_utilizador") or "COLABORADOR").strip().upper()
    if not username or not password:
        return Response({"detail": "username e password são obrigatórios."}, status=400)
    if User.objects.filter(username=username).exists():
        return Response({"detail": "Utilizador já existe."}, status=400)

    user = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        first_name=request.data.get("first_name", ""),
        last_name=request.data.get("last_name", ""),
        is_staff=(tipo == "ADMIN"),
    )
    basededados.criar_ou_atualizar_perfil(
        user.id,
        tipo,
        is_rececionista=bool(request.data.get("is_rececionista", False)),
        id_clinica=request.data.get("id_clinica"),
        id_medico=request.data.get("id_medico"),
    )
    return Response({"id": user.id, "username": user.username, "tipo_utilizador": tipo}, status=201)


# ---------------------------------------------------------------------------
# Dashboard & Sincronização Incremental (ADM Aula 10)
# ---------------------------------------------------------------------------

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard_view(request):
    eh_cliente = perms.is_cliente(request.user)
    clinica_id = perms.clinica_do_utilizador(request.user) if eh_cliente else None
    encomendas = basededados.listar_encomendas(id_clinica=clinica_id)
    trabalhos = basededados.listar_trabalhos(id_clinica=clinica_id)
    if eh_cliente:
        hoje = date.today()
        total_atrasadas = sum(
            1
            for e in encomendas
            if e.get("data_prevista_entrega")
            and e["data_prevista_entrega"] < hoje
            and e.get("estado") not in {"Concluída", "Cancelada"}
        )
    else:
        total_atrasadas = len(basededados.listar_vista("vw_encomendas_atrasadas"))
    return Response(
        {
            "total_encomendas": len(encomendas),
            "total_trabalhos": len(trabalhos),
            "trabalhos_concluidos": sum(1 for t in trabalhos if t.get("estado") in {"Concluído", "Entregue"}),
            "trabalhos_em_curso": sum(1 for t in trabalhos if t.get("estado") not in {"Concluído", "Entregue", "Cancelado"}),
            "encomendas_atrasadas": total_atrasadas,
        }
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def sync_view(request):
    """Endpoint de sincronização incremental (ADM Aula 10: `/api/sync/?desde=...`)."""
    eh_cliente = perms.is_cliente(request.user)
    clinica_id = perms.clinica_do_utilizador(request.user) if eh_cliente else None
    desde = (request.query_params.get("desde") or "").strip() or None
    desde_dt = None
    if desde:
        try:
            desde_dt = datetime.fromisoformat(desde.replace("Z", "+00:00"))
        except ValueError:
            desde_dt = None

    trabalhos = basededados.listar_trabalhos(id_clinica=clinica_id, desde=desde_dt)
    etapas = basededados.listar_etapas_trabalho(id_clinica=clinica_id, desde=desde_dt)
    ficheiros = basededados.listar_ficheiros(id_clinica=clinica_id, apenas_visiveis_cliente=eh_cliente)
    fotografias = basededados.listar_fotografias(
        id_clinica=clinica_id,
        desde=desde_dt,
        apenas_visiveis_cliente=eh_cliente,
    )
    clinicas = basededados.listar_clinicas(id_clinica=clinica_id)
    medicos = basededados.listar_medicos(id_clinica=clinica_id)
    pacientes = basededados.listar_pacientes(id_clinica=clinica_id)
    notificacoes = basededados.listar_notificacoes(user_id=request.user.id, desde=desde_dt)
    notas = basededados.listar_notas(apenas_visiveis_cliente=eh_cliente)
    tipos_trabalho = basededados.listar_tipos_trabalho()
    cores = basededados.listar_cores()
    colaboradores = [] if eh_cliente else basededados.listar_colaboradores()

    return Response(
        {
            "servidor_agora": timezone.now().isoformat(),
            "desde": desde,
            "trabalhos": [_trabalho_portal(t, is_clinica=eh_cliente) for t in trabalhos],
            "etapas": [
                {
                    "id": e["id_etapa"],
                    "trabalho_id": e["id_trabalho"],
                    "nome": e["designacao"],
                    "ordem": e["ordem"],
                    "estado": e["estado"],
                    "trabalho_descricao": e.get("trabalho_descricao") or "",
                    "colaborador_id": e.get("colaborador_id"),
                    "colaborador_username": e.get("colaborador_username") or "",
                    "data_inicio": e["data_inicio"].isoformat() if e.get("data_inicio") else None,
                    "data_fim": e["data_fim"].isoformat() if e.get("data_fim") else None,
                }
                for e in etapas
            ],
            "ficheiros": [
                {
                    "id": f["id_ficheiro"],
                    "trabalho_id": f["id_trabalho"],
                    "nome": f["nome"],
                    "formato": f.get("formato") or "STL",
                    "tipo": "stl" if (f.get("formato") or "").upper() == "STL" else "ficheiro",
                    "visivel_cliente": bool(f.get("visivel_cliente", True)),
                    "url": request.build_absolute_uri(f"/api/ficheiros/{f['id_ficheiro']}/download/"),
                }
                for f in ficheiros
            ],
            "fotografias": fotografias,
            "clientes": clinicas,
            "medicos": medicos,
            "pacientes": pacientes,
            "notas": notas,
            "notificacoes": notificacoes,
            "tipos_trabalho": tipos_trabalho,
            "cores": cores,
            "colaboradores": colaboradores,
        }
    )


# ---------------------------------------------------------------------------
# Clínicas, Médicos, Pacientes, Materiais e Catálogos
# ---------------------------------------------------------------------------

@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def clinicas_view(request):
    eh_cliente = perms.is_cliente(request.user)
    if request.method == "GET":
        cid = perms.clinica_do_utilizador(request.user) if eh_cliente else None
        return Response(basededados.listar_clinicas(id_clinica=cid))
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    ser = ClinicaSerializer(data=request.data)
    if not ser.is_valid():
        return Response(ser.errors, status=400)
    try:
        row = basededados.inserir_clinica(
            nome=ser.validated_data["nome"],
            nif=ser.validated_data["nif"],
            morada=ser.validated_data.get("morada") or "",
            telefone=ser.validated_data.get("telefone") or "",
            email=ser.validated_data.get("email") or "",
        )
    except DatabaseError as exc:
        return Response({"detail": basededados.extract_pg_error(exc)}, status=400)
    return Response(row, status=201)


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def clinica_detail_view(request, pk: int):
    if request.method == "GET":
        if perms.is_cliente(request.user) and pk != perms.clinica_do_utilizador(request.user):
            return Response({"detail": "Sem permissão."}, status=403)
        row = basededados.obter_clinica(pk)
        return Response(row) if row else Response({"detail": "Não encontrada."}, status=404)
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    if request.method == "PATCH":
        row = basededados.atualizar_clinica(pk, request.data)
        return Response(row) if row else Response({"detail": "Não encontrada."}, status=404)
    try:
        basededados.apagar_clinica(pk)
    except DatabaseError as exc:
        return Response({"detail": basededados.extract_pg_error(exc)}, status=400)
    return Response(status=204)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def medicos_view(request):
    eh_cliente = perms.is_cliente(request.user)
    if request.method == "GET":
        cid = perms.clinica_do_utilizador(request.user) if eh_cliente else None
        return Response(basededados.listar_medicos(id_clinica=cid))
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    ser = MedicoSerializer(data=request.data)
    if not ser.is_valid():
        return Response(ser.errors, status=400)
    row = basededados.inserir_medico(
        nome=ser.validated_data["nome"],
        id_clinica=ser.validated_data["id_clinica"],
        especialidade=ser.validated_data.get("especialidade") or "",
        contato=ser.validated_data.get("contato") or "",
    )
    return Response(row, status=201)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def pacientes_view(request):
    eh_cliente = perms.is_cliente(request.user)
    if request.method == "GET":
        cid = perms.clinica_do_utilizador(request.user) if eh_cliente else None
        return Response(basededados.listar_pacientes(id_clinica=cid))
    ser = PacienteSerializer(data=request.data)
    if not ser.is_valid():
        return Response(ser.errors, status=400)
    row = basededados.inserir_paciente(
        nome=ser.validated_data["nome"],
        data_nascimento=ser.validated_data.get("data_nascimento"),
        genero=ser.validated_data.get("genero") or "",
        contato=ser.validated_data.get("contato") or "",
    )
    return Response(row, status=201)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def materiais_view(request):
    if request.method == "GET":
        return Response(basededados.listar_materiais())
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    ser = MaterialSerializer(data=request.data)
    if not ser.is_valid():
        return Response(ser.errors, status=400)
    row = basededados.inserir_material(
        designacao=ser.validated_data["designacao"],
        unidade_medida=ser.validated_data.get("unidade_medida") or "",
        lote=ser.validated_data.get("lote") or "",
        descricao=ser.validated_data.get("descricao") or "",
    )
    return Response(row, status=201)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def tipos_trabalho_view(request):
    return Response(basededados.listar_tipos_trabalho())


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def cores_view(request):
    return Response(basededados.listar_cores())


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dentes_view(request):
    return Response(basededados.listar_dentes())


# ---------------------------------------------------------------------------
# Encomendas e Trabalhos (Procedimentos Armazenados PL/pgSQL)
# ---------------------------------------------------------------------------

@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def encomendas_view(request):
    eh_cliente = perms.is_cliente(request.user)
    if request.method == "GET":
        cid = perms.clinica_do_utilizador(request.user) if eh_cliente else None
        return Response(basededados.listar_encomendas(id_clinica=cid))

    ser = EncomendaCompletaInputSerializer(data=request.data)
    if not ser.is_valid():
        return Response(ser.errors, status=400)
    d = ser.validated_data
    try:
        id_enc, id_trab = basededados.criar_encomenda_completa(
            id_medico=d["id_medico"],
            id_paciente=d["id_paciente"],
            data_prevista=d.get("data_prevista_entrega"),
            obs=d.get("observacoes"),
            info_clinica=d.get("informacoes_clinicas"),
            id_tipo_trabalho=d["id_tipo_trabalho"],
            id_cor=d.get("id_cor"),
            desc_trabalho=d.get("descricao_trabalho"),
        )
    except DatabaseError as exc:
        return Response({"detail": basededados.extract_pg_error(exc)}, status=400)
    return Response({"id_encomenda": id_enc, "id_trabalho": id_trab}, status=201)


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def encomenda_detail_view(request, pk: int):
    enc = basededados.obter_encomenda(pk)
    if not enc:
        return Response({"detail": "Encomenda não encontrada."}, status=404)
    if perms.is_cliente(request.user) and enc["id_clinica"] != perms.clinica_do_utilizador(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    if request.method == "GET":
        enc["trabalhos"] = basededados.listar_trabalhos(id_encomenda=pk)
        enc["historico"] = basededados.listar_historico(id_encomenda=pk)
        return Response(enc)
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    if request.method == "PATCH":
        try:
            return Response(basededados.atualizar_encomenda(pk, request.data))
        except DatabaseError as exc:
            return Response({"detail": basededados.extract_pg_error(exc)}, status=400)
    try:
        basededados.apagar_encomenda(pk)
    except DatabaseError as exc:
        return Response({"detail": basededados.extract_pg_error(exc)}, status=400)
    return Response(status=204)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def encomenda_cancelar_view(request, pk: int):
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    motivo = (request.data.get("motivo") or "Cancelado pelo laboratório").strip()
    try:
        basededados.cancelar_encomenda(pk, motivo)
    except DatabaseError as exc:
        return Response({"detail": basededados.extract_pg_error(exc)}, status=400)
    return Response(basededados.obter_encomenda(pk))


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def trabalhos_view(request):
    eh_cliente = perms.is_cliente(request.user)
    if request.method == "GET":
        cid = perms.clinica_do_utilizador(request.user) if eh_cliente else None
        return Response(basededados.listar_trabalhos(id_clinica=cid))
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    try:
        id_trab = basededados.adicionar_trabalho(
            id_encomenda=int(request.data["id_encomenda"]),
            id_tipo_trabalho=int(request.data["id_tipo_trabalho"]),
            id_cor=int(request.data["id_cor"]) if request.data.get("id_cor") else None,
            desc_trabalho=request.data.get("descricao") or "",
            material=request.data.get("material") or "",
        )
    except (KeyError, ValueError, DatabaseError) as exc:
        msg = basededados.extract_pg_error(exc) if isinstance(exc, DatabaseError) else str(exc)
        return Response({"detail": msg}, status=400)
    return Response(basededados.obter_trabalho(id_trab), status=201)


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def trabalho_detail_view(request, pk: int):
    trab = basededados.obter_trabalho(pk)
    if not trab:
        return Response({"detail": "Trabalho não encontrado."}, status=404)
    if perms.is_cliente(request.user) and trab["id_clinica"] != perms.clinica_do_utilizador(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    if request.method == "GET":
        trab["etapas"] = basededados.listar_etapas_trabalho(id_trabalho=pk)
        trab["dentes"] = basededados.listar_dentes_trabalho(pk)
        return Response(trab)
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    return Response(basededados.atualizar_trabalho(pk, request.data))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def trabalho_avancar_view(request, pk: int):
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    try:
        basededados.avancar_etapa_trabalho(pk)
    except DatabaseError as exc:
        return Response({"detail": basededados.extract_pg_error(exc)}, status=400)
    return Response(basededados.obter_trabalho(pk))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def trabalho_progresso_view(request, pk: int):
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    try:
        perc = int(request.data.get("percentagem", 0))
        basededados.atualizar_progresso_trabalho(pk, perc)
    except (ValueError, DatabaseError) as exc:
        msg = basededados.extract_pg_error(exc) if isinstance(exc, DatabaseError) else str(exc)
        return Response({"detail": msg}, status=400)
    return Response(basededados.obter_trabalho(pk))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def trabalho_acao_portal_view(request, pk: int, acao: str):
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    if acao == "advance":
        try:
            basededados.avancar_etapa_trabalho(pk)
        except DatabaseError as exc:
            return Response({"detail": basededados.extract_pg_error(exc)}, status=400)
    elif acao == "assign":
        basededados.atualizar_trabalho(pk, {"colaborador_atual_id": request.user.id, "aceite": True})
    elif acao == "assume":
        id_etapa = request.data.get("id_etapa") or request.data.get("etapa_id")
        if not id_etapa:
            return Response({"detail": "Indique a etapa a assumir (id_etapa)."}, status=400)
        try:
            basededados.assumir_etapa(pk, int(id_etapa), request.user.id)
        except (ValueError, DatabaseError) as exc:
            msg = basededados.extract_pg_error(exc) if isinstance(exc, DatabaseError) else str(exc)
            return Response({"detail": msg}, status=400)
    elif acao == "finish_stage":
        id_etapa = request.data.get("id_etapa") or request.data.get("etapa_id")
        sub_acao = (request.data.get("acao") or "encaminhar").strip().lower()
        prox_colab = request.data.get("proximo_colaborador_id")
        prox_etapa = request.data.get("proxima_etapa_id")
        motivo = (request.data.get("motivo") or "").strip() or None
        if not id_etapa:
            return Response({"detail": "id_etapa obrigatório."}, status=400)
        try:
            basededados.finalizar_etapa_transicao(
                int(id_etapa),
                sub_acao,
                proximo_colaborador_id=int(prox_colab) if prox_colab else None,
                proxima_etapa_id=int(prox_etapa) if prox_etapa else None,
                motivo_standby=motivo,
            )
        except (ValueError, DatabaseError) as exc:
            msg = basededados.extract_pg_error(exc) if isinstance(exc, DatabaseError) else str(exc)
            return Response({"detail": msg}, status=400)
    elif acao == "hold":
        motivo = (request.data.get("motivo") or "").strip()
        if not motivo:
            return Response({"detail": "Indique a justificação para standby."}, status=400)
        basededados.atualizar_trabalho(pk, {"estado": "Standby", "motivo_standby": motivo})
    elif acao == "resume":
        basededados.atualizar_trabalho(pk, {"estado": "Em Processamento", "motivo_standby": ""})
    elif acao == "complete":
        basededados.atualizar_trabalho(pk, {"estado": "Concluído", "percentagem_conclusao": 100, "data_conclusao": date.today()})
    elif acao == "deliver":
        basededados.atualizar_trabalho(pk, {"estado": "Entregue", "percentagem_conclusao": 100})
    elif acao == "accept":
        perfil = perms.obter_perfil(request.user) or {}
        if not (perms.is_admin(request.user) or bool(perfil.get("is_rececionista"))):
            return Response({"detail": "Apenas administradores ou rececionistas podem aceitar trabalhos."}, status=403)
        data_limite = (request.data.get("data_limite") or request.data.get("dataLimite") or "").strip()
        if not data_limite:
            return Response({"detail": "A data limite é obrigatória ao aceitar o trabalho."}, status=400)
        try:
            basededados.aceitar_trabalho(pk, data_limite)
        except DatabaseError as exc:
            return Response({"detail": basededados.extract_pg_error(exc)}, status=400)
    else:
        return Response({"detail": "Ação desconhecida."}, status=400)
    return Response(basededados.obter_trabalho(pk))


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def colaboradores_view(request):
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    return Response(basededados.listar_colaboradores())


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def etapas_trabalho_view(request):
    eh_cliente = perms.is_cliente(request.user)
    if request.method == "GET":
        cid = perms.clinica_do_utilizador(request.user) if eh_cliente else None
        tid = request.query_params.get("id_trabalho")
        return Response(basededados.listar_etapas_trabalho(id_trabalho=int(tid) if tid else None, id_clinica=cid))
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    row = basededados.inserir_etapa_trabalho(
        id_trabalho=int(request.data["id_trabalho"]),
        designacao=request.data["designacao"],
        ordem=int(request.data.get("ordem", 1)),
        estado=request.data.get("estado", "Pendente"),
        colaborador_id=request.user.id,
    )
    return Response(row, status=201)


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def etapa_update_view(request, pk: int):
    """Atualização de etapa para o Padrão Outbox da Aula 10 de ADM (`PATCH /api/etapas/<id>/`)."""
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    row = basededados.atualizar_etapa_trabalho(
        pk,
        estado=request.data.get("estado"),
        colaborador_id=request.user.id,
    )
    if not row:
        return Response({"detail": "Etapa não encontrada."}, status=404)
    return Response(row)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def grupo_dentes_create_view(request):
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    grupo = basededados.criar_grupo_dentes(
        id_trabalho=int(request.data["id_trabalho"]),
        designacao=request.data.get("designacao", "Grupo"),
        observacoes=request.data.get("observacoes", ""),
        id_material=request.data.get("id_material"),
        id_cor=request.data.get("id_cor"),
    )
    dentes = request.data.get("numeros_fdi") or request.data.get("dentes") or []
    if grupo and dentes:
        try:
            basededados.associar_dentes(grupo["id_grupo"], [int(x) for x in dentes])
        except DatabaseError as exc:
            return Response({"detail": basededados.extract_pg_error(exc)}, status=400)
    return Response(grupo, status=201)


# ---------------------------------------------------------------------------
# Ficheiros (STL) e Fotografias Clínicas (ADM Aulas 11 e 12)
# ---------------------------------------------------------------------------

def _parse_visivel_cliente(request, eh_cliente: bool) -> bool:
    if eh_cliente:
        return True
    vis = str(request.data.get("visibilidade") or "").strip().lower()
    if vis in {"interna", "interno", "lab"}:
        return False
    if vis in {"cliente", "publica", "pública"}:
        return True
    raw = request.data.get("visivel_cliente")
    if raw is None:
        return True
    return str(raw).strip().lower() in {"1", "true", "sim", "yes"}


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def ficheiros_view(request):
    eh_cliente = perms.is_cliente(request.user)
    cid = perms.clinica_do_utilizador(request.user) if eh_cliente else None
    if request.method == "GET":
        return Response(basededados.listar_ficheiros(id_clinica=cid, apenas_visiveis_cliente=eh_cliente))

    uploaded = request.FILES.get("ficheiro") or request.FILES.get("file")
    id_trabalho = request.data.get("id_trabalho") or request.data.get("trabalho_id") or request.data.get("trabalhoId")
    if not uploaded or not id_trabalho:
        return Response({"detail": "ficheiro e id_trabalho são obrigatórios."}, status=400)
    if uploaded.size > MAX_UPLOAD_BYTES:
        return Response({"detail": "Ficheiro excede 100 MB."}, status=400)

    ext = Path(uploaded.name).suffix.lstrip(".").upper() or "BIN"
    raw_bytes = uploaded.read()
    uploaded.seek(0)
    rel_path = _save_uploaded_file(uploaded, "ficheiros")
    visivel = _parse_visivel_cliente(request, eh_cliente)
    row = basededados.inserir_ficheiro(
        int(id_trabalho),
        uploaded.name,
        ext,
        rel_path,
        visivel_cliente=visivel,
        conteudo=raw_bytes,
    )
    return Response(row, status=201)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def ficheiro_download_view(request, pk: int):
    reg = basededados.obter_ficheiro(pk)
    if not reg:
        return Response({"detail": "Ficheiro não encontrado."}, status=404)
    if perms.is_cliente(request.user) and (
        reg["id_clinica"] != perms.clinica_do_utilizador(request.user) or not reg.get("visivel_cliente", True)
    ):
        return Response({"detail": "Sem permissão."}, status=403)
    full_path = Path(settings.MEDIA_ROOT) / basededados.normalize_media_path(reg["caminho"])
    if full_path.exists():
        return FileResponse(open(full_path, "rb"), as_attachment=True, filename=reg["nome"])
    if reg.get("conteudo"):
        resp = HttpResponse(bytes(reg["conteudo"]), content_type="application/octet-stream")
        resp["Content-Disposition"] = f'attachment; filename="{reg["nome"]}"'
        return resp
    return Response({"detail": "Ficheiro indisponível em disco."}, status=404)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def fotografias_view(request):
    eh_cliente = perms.is_cliente(request.user)
    cid = perms.clinica_do_utilizador(request.user) if eh_cliente else None
    if request.method == "GET":
        return Response(basededados.listar_fotografias(id_clinica=cid, apenas_visiveis_cliente=eh_cliente))

    uploaded = request.FILES.get("ficheiro") or request.FILES.get("foto") or request.FILES.get("file")
    id_trabalho = request.data.get("id_trabalho") or request.data.get("trabalho_id") or request.data.get("trabalhoId")
    if not uploaded or not id_trabalho:
        return Response({"detail": "ficheiro e id_trabalho são obrigatórios."}, status=400)
    rel_path = _save_uploaded_file(uploaded, "fotografias")
    visivel = _parse_visivel_cliente(request, eh_cliente)
    row = basededados.inserir_fotografia(int(id_trabalho), rel_path, visivel_cliente=visivel)
    return Response(row, status=201)


# ---------------------------------------------------------------------------
# Notas, Notificações e Vistas Analíticas PostgreSQL (ABD)
# ---------------------------------------------------------------------------

@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def notas_view(request):
    eh_cliente = perms.is_cliente(request.user)
    if request.method == "GET":
        tid = request.query_params.get("id_trabalho")
        return Response(
            basededados.listar_notas(
                id_trabalho=int(tid) if tid else None,
                apenas_visiveis_cliente=eh_cliente,
            )
        )
    ser = NotaTrabalhoSerializer(data=request.data)
    if not ser.is_valid():
        return Response(ser.errors, status=400)
    visivel = True if eh_cliente else bool(ser.validated_data.get("visivel_cliente", False))
    row = basededados.inserir_nota(
        id_trabalho=ser.validated_data["id_trabalho"],
        autor_id=request.user.id,
        conteudo=ser.validated_data["conteudo"],
        visivel_cliente=visivel,
    )
    return Response(row, status=201)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def notificacoes_view(request):
    return Response(basededados.listar_notificacoes(user_id=request.user.id))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def notificacao_ler_view(request, pk: int):
    row = basededados.marcar_notificacao_lida(pk, user_id=request.user.id)
    return Response(row) if row else Response({"detail": "Não encontrada."}, status=404)


def _vista_response(request, nome_vista: str):
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=403)
    return Response(basededados.listar_vista(nome_vista))


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def vista_encomendas_detalhe(request):
    return _vista_response(request, "vw_encomendas_detalhe")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def vista_trabalhos_producao(request):
    return _vista_response(request, "vw_trabalhos_producao")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def vista_encomendas_atrasadas(request):
    return _vista_response(request, "vw_encomendas_atrasadas")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def vista_encomendas_resumo(request):
    return _vista_response(request, "vw_encomendas_resumo")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def vista_materiais_por_trabalho(request):
    return _vista_response(request, "vw_materiais_por_trabalho")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def vista_producao_por_clinica(request):
    return _vista_response(request, "vw_producao_por_clinica")
