"""
Ponte REST do Portal Web e App Mobile (ABD Aula 12 — `@api_view` + `basededados.py`).

Sem modelos ORM: todos os dados são lidos/gravados em PostgreSQL através de
`lab/basededados.py` e expostos em JSON compatível com o frontend web e Flutter.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import date, timedelta
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import DatabaseError
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from . import basededados, permissions as perms
from .serializers import ContactoPublicoSerializer, NewsletterSerializer

User = get_user_model()


def _iso(val: Any) -> str | None:
    if val is None:
        return None
    if hasattr(val, "isoformat"):
        return val.isoformat()
    return str(val)


def _estado_portal(estado_bd: str) -> str:
    mapa = {
        "Em Avaliação": "em_avaliacao",
        "Por iniciar": "por_iniciar",
        "Pendente": "por_iniciar",
        "Em Processamento": "em_processamento",
        "Em Produção": "em_processamento",
        "Em Curso": "em_processamento",
        "Em Execução": "em_processamento",
        "Em Prova": "em_prova",
        "Standby": "em_espera",
        "Em Espera": "em_espera",
        "Concluído": "concluido",
        "Entregue": "entregue",
        "Cancelado": "cancelado",
    }
    return mapa.get(estado_bd or "", "por_iniciar")


def _session_payload(user, token_key: str) -> dict[str, Any]:
    perfil = basededados.obter_perfil_utilizador(user.id)
    tipo = "ADMIN" if user.is_superuser else (perfil or {}).get("tipo_utilizador", "CLIENTE")
    role_map = {"ADMIN": "admin", "COLABORADOR": "tecnico", "CLIENTE": "clinica"}
    nome = f"{user.first_name} {user.last_name}".strip() or user.username
    return {
        "token": token_key,
        "id": str(user.id),
        "userId": user.id,
        "username": user.username,
        "email": user.email,
        "nome": nome,
        "role": role_map.get(tipo, "clinica"),
        "perfil": tipo,
        "tipoUtilizador": tipo,
        "clinicaId": str(perfil["id_clinica"]) if perfil and perfil.get("id_clinica") else None,
        "cliente_id": perfil.get("id_clinica") if perfil else None,
        "medicoId": str(perfil["id_medico"]) if perfil and perfil.get("id_medico") else None,
    }


def _trabalho_portal(t: dict[str, Any], is_clinica: bool = False) -> dict[str, Any]:
    etapas = basededados.listar_etapas_trabalho(id_trabalho=t["id_trabalho"])
    dentes_rows = basededados.listar_dentes_trabalho(t["id_trabalho"])
    dentes = [int(d["numero_fdi"]) for d in dentes_rows if d.get("numero_fdi") is not None]
    etapa_atual = next((e for e in etapas if e["estado"] != "Concluída"), etapas[-1] if etapas else None)

    item: dict[str, Any] = {
        "id": str(t["id_trabalho"]),
        "idTrabalho": t["id_trabalho"],
        "encomendaId": str(t["id_encomenda"]),
        "referencia": f"ENC-{t['id_encomenda']:04d}-{t['id_trabalho']}",
        "clinicaId": str(t["id_clinica"]),
        "clinicaNome": t["clinica_nome"],
        "medicoId": str(t["id_medico"]),
        "medicoNome": t["medico_nome"],
        "paciente": t["paciente_nome"],
        "pacienteGenero": t.get("paciente_genero") or "",
        "pacienteIdade": t.get("paciente_idade"),
        "tipoTrabalhoId": str(t["id_tipo_trabalho"]),
        "tipoTrabalho": t["tipo_trabalho"],
        "cor": t.get("cor_codigo") or "",
        "material": t.get("material") or "",
        "natureza": t.get("natureza") or "digital",
        "materialFisicoEnviado": t.get("material_fisico_enviado") or "",
        "dataProximaConsulta": _iso(t.get("data_proxima_consulta")),
        "dataAceitacao": _iso(t.get("data_aceitacao")),
        "dataLimite": _iso(t.get("data_limite")),
        "descricao": t.get("descricao") or "",
        "estado": _estado_portal(t.get("estado", "")),
        "estadoBd": t.get("estado", ""),
        "percentagem": int(t.get("percentagem_conclusao") or 0),
        "aceite": bool(t.get("aceite")),
        "dataEntrega": _iso(t.get("data_limite") or t.get("data_prevista_entrega")),
        "dentes": dentes,
    }
    if not is_clinica:
        item["etapaAtualId"] = str(etapa_atual["id_etapa"]) if etapa_atual else ""
        item["etapaAtual"] = etapa_atual["designacao"] if etapa_atual else ""
        item["atribuidoA"] = t.get("colaborador_username") or ""
        item["motivoStandby"] = t.get("motivo_standby") or ""
        item["etapas"] = [
            {
                "id": str(e["id_etapa"]),
                "nome": e["designacao"],
                "ordem": e["ordem"],
                "estado": e["estado"],
                "inicio": _iso(e.get("data_inicio")),
                "fim": _iso(e.get("data_fim")),
            }
            for e in etapas
        ]
    return item


@api_view(["POST"])
@permission_classes([AllowAny])
def omd_login_view(request):
    """Autenticação de médico dentista por Cédula OMD + PIN (via basededados.py)."""
    omd = (request.data.get("omd") or request.data.get("numero_ordem") or "").strip()
    pin = (request.data.get("pin") or "").strip()
    if not omd or not pin:
        return Response({"detail": "Cédula OMD e PIN são obrigatórios."}, status=status.HTTP_400_BAD_REQUEST)

    acesso = basededados.obter_medico_por_omd(omd)
    if not acesso or str(acesso["pin"]).strip() != pin:
        return Response({"detail": "Cédula OMD ou PIN inválidos."}, status=status.HTTP_401_UNAUTHORIZED)

    # Localiza ou cria utilizador Django associado ao médico para emitir Token DRF
    perfil = basededados.executar_select_um(
        "SELECT user_id FROM perfil_utilizador WHERE id_medico = %s LIMIT 1;",
        [acesso["id_medico"]],
    )
    if perfil:
        user = User.objects.get(id=perfil["user_id"])
    else:
        username = f"omd_{acesso['id_medico']}"
        user, created = User.objects.get_or_create(
            username=username,
            defaults={"first_name": acesso["nome"], "email": f"{username}@labcd.local"},
        )
        if created:
            user.set_unusable_password()
            user.save(update_fields=["password"])
        basededados.criar_ou_atualizar_perfil(
            user.id,
            "CLIENTE",
            id_clinica=acesso["id_clinica"],
            id_medico=acesso["id_medico"],
        )

    token, _ = Token.objects.get_or_create(user=user)
    payload = _session_payload(user, token.key)
    payload["omd"] = acesso["numero_ordem"]
    return Response(payload)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def portal_bootstrap_view(request):
    """Devolve o pacote consolidado do portal (filtrado por clínica se perfil CLIENTE)."""
    eh_cliente = perms.is_cliente(request.user)
    clinica_id = perms.clinica_do_utilizador(request.user) if eh_cliente else None

    clinicas = basededados.listar_clinicas(id_clinica=clinica_id)
    medicos = basededados.listar_medicos(id_clinica=clinica_id)
    tipos = basededados.listar_tipos_trabalho()
    materiais = basededados.listar_materiais()
    cores = basededados.listar_cores()
    trabalhos = basededados.listar_trabalhos(id_clinica=clinica_id)
    solicitacoes = basededados.listar_solicitacoes(id_clinica=clinica_id)
    mensagens = basededados.listar_mensagens(id_clinica=clinica_id)
    notificacoes = basededados.listar_notificacoes(user_id=request.user.id)
    ficheiros = basededados.listar_ficheiros(id_clinica=clinica_id, apenas_visiveis_cliente=eh_cliente)
    notas = basededados.listar_notas(apenas_visiveis_cliente=eh_cliente)

    return Response(
        {
            "clinicas": [
                {
                    "id": str(c["id_clinica"]),
                    "nome": c["nome"],
                    "nif": c["nif"],
                    "morada": c.get("morada") or "",
                    "telefone": c.get("telefone") or "",
                    "email": c.get("email") or "",
                    "ativa": bool(c.get("ativa", True)),
                    "validada": bool(c.get("validada", True)),
                    "faturacao": c.get("faturacao") or "Mensal",
                }
                for c in clinicas
            ],
            "medicos": [
                {
                    "id": str(m["id_medico"]),
                    "clinicaId": str(m["id_clinica"]),
                    "nome": m["nome"],
                    "especialidade": m.get("especialidade") or "",
                    "omd": m.get("numero_ordem") or "",
                }
                for m in medicos
            ],
            "tipos": [
                {
                    "id": str(tp["id_tipo_trabalho"]),
                    "nome": tp["designacao"],
                    "descricao": tp.get("descricao") or "",
                }
                for tp in tipos
            ],
            "materiais": [
                {
                    "id": str(mat["id_material"]),
                    "nome": mat["designacao"],
                    "unidade": mat.get("unidade_medida") or "",
                    "lote": mat.get("lote") or "",
                }
                for mat in materiais
            ],
            "cores": cores,
            "trabalhos": [_trabalho_portal(t, is_clinica=eh_cliente) for t in trabalhos],
            "pedidosTrabalho": [_trabalho_portal(t, is_clinica=eh_cliente) for t in trabalhos if not t.get("aceite")],
            "solicitacoes": solicitacoes,
            "mensagens": mensagens,
            "notificacoes": notificacoes,
            "ficheiros": [
                {
                    "id": str(f["id_ficheiro"]),
                    "trabalhoId": str(f["id_trabalho"]),
                    "nome": f["nome"],
                    "formato": f.get("formato") or "STL",
                    "downloadUrl": f"/api/ficheiros/{f['id_ficheiro']}/download/",
                }
                for f in ficheiros
            ],
            "notas": notas,
        }
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def public_contact_view(request):
    ser = ContactoPublicoSerializer(data=request.data)
    if not ser.is_valid():
        return Response(ser.errors, status=status.HTTP_400_BAD_REQUEST)
    row = basededados.inserir_contacto_publico(**ser.validated_data)
    return Response({"id": row["id_contacto"], "detail": "Contacto registado."}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([AllowAny])
def public_newsletter_view(request):
    ser = NewsletterSerializer(data=request.data)
    if not ser.is_valid():
        return Response(ser.errors, status=status.HTTP_400_BAD_REQUEST)
    basededados.inserir_newsletter(**ser.validated_data)
    return Response({"detail": "Subscrição registada."}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([AllowAny])
def password_reset_request_view(request):
    email = (request.data.get("email") or "").strip().lower()
    user = User.objects.filter(email__iexact=email).first()
    if not user:
        return Response({"detail": "Se o email existir, foi gerado um código de recuperação."})
    codigo = f"{secrets.randbelow(900000) + 100000}"
    code_hash = hashlib.sha256(codigo.encode("utf-8")).hexdigest()
    basededados.criar_codigo_recuperacao(user.id, code_hash, timezone.now() + timedelta(minutes=15))
    payload = {"detail": "Código gerado."}
    if settings.DEBUG:
        payload["codigoDemo"] = codigo
    return Response(payload)


@api_view(["POST"])
@permission_classes([AllowAny])
def password_reset_confirm_view(request):
    email = (request.data.get("email") or "").strip().lower()
    codigo = (request.data.get("code") or request.data.get("codigo") or "").strip()
    nova_pass = (request.data.get("password") or request.data.get("novaPassword") or "").strip()
    if not email or not codigo or len(nova_pass) < 6:
        return Response({"detail": "Email, código e nova palavra-passe (mín. 6) são obrigatórios."}, status=400)
    user = User.objects.filter(email__iexact=email).first()
    if not user:
        return Response({"detail": "Código inválido ou expirado."}, status=400)
    code_hash = hashlib.sha256(codigo.encode("utf-8")).hexdigest()
    registo = basededados.obter_codigo_recuperacao_valido(user.id, code_hash)
    if not registo:
        return Response({"detail": "Código inválido ou expirado."}, status=400)
    user.set_password(nova_pass)
    user.save(update_fields=["password"])
    basededados.marcar_codigo_recuperacao_usado(registo["id_codigo"])
    Token.objects.filter(user=user).delete()
    return Response({"detail": "Palavra-passe atualizada."})


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def pedidos_trabalho_view(request):
    eh_cliente = perms.is_cliente(request.user)
    clinica_id = perms.clinica_do_utilizador(request.user) if eh_cliente else None

    if request.method == "GET":
        trabalhos = basededados.listar_trabalhos(id_clinica=clinica_id)
        return Response([_trabalho_portal(t, is_clinica=eh_cliente) for t in trabalhos])

    # POST: cria encomenda + trabalho via CALL sp_criar_encomenda_completa
    perfil = perms.obter_perfil(request.user) or {}
    id_medico = request.data.get("medicoId") or request.data.get("id_medico") or perfil.get("id_medico")
    if not id_medico:
        meds = basededados.listar_medicos(id_clinica=clinica_id)
        if meds:
            id_medico = meds[0]["id_medico"]
    if not id_medico:
        return Response({"detail": "Médico obrigatório."}, status=400)

    paciente_nome = (request.data.get("paciente") or "Paciente").strip()
    paciente_genero = (request.data.get("sexo") or request.data.get("genero") or "").strip()
    idade_raw = request.data.get("idade")
    paciente_idade = int(idade_raw) if str(idade_raw or "").strip().isdigit() else None
    pac = basededados.inserir_paciente(
        nome=paciente_nome,
        genero=paciente_genero,
        idade=paciente_idade,
    )
    tipos = basededados.listar_tipos_trabalho()
    id_tipo = request.data.get("tipoTrabalhoId") or request.data.get("id_tipo_trabalho") or (tipos[0]["id_tipo_trabalho"] if tipos else None)
    if not id_tipo:
        return Response({"detail": "Tipo de trabalho obrigatório."}, status=400)

    data_prev = request.data.get("dataEntrega") or request.data.get("data_prevista_entrega")
    if not data_prev:
        data_prev = (date.today() + timedelta(days=7)).isoformat()

    try:
        id_enc, id_trab = basededados.criar_encomenda_completa(
            id_medico=int(id_medico),
            id_paciente=int(pac["id_paciente"]),
            data_prevista=data_prev,
            obs=request.data.get("notas") or request.data.get("observacoes") or "",
            info_clinica=request.data.get("infoClinica") or "",
            id_tipo_trabalho=int(id_tipo),
            id_cor=int(request.data["id_cor"]) if request.data.get("id_cor") else None,
            desc_trabalho=request.data.get("descricao") or request.data.get("material") or "Trabalho portal",
        )
    except DatabaseError as exc:
        return Response({"detail": basededados.extract_pg_error(exc)}, status=400)

    natureza = (request.data.get("natureza") or "digital").strip().lower()
    if natureza not in {"fisico", "digital"}:
        natureza = "digital"
    basededados.atualizar_trabalho(
        id_trab,
        {
            "estado": "Em Avaliação",
            "aceite": False,
            "natureza": natureza,
            "material": request.data.get("material") or "",
            "material_fisico_enviado": (request.data.get("material_fisico_enviado") or "").strip() or None,
            "data_proxima_consulta": (request.data.get("data_proxima_consulta") or "").strip() or None,
        },
    )
    basededados.gerar_etapas_por_tipo(id_trab)

    dentes = request.data.get("dentes") or []
    if dentes:
        grupo = basededados.criar_grupo_dentes(id_trabalho=id_trab, designacao="Dentes selecionados")
        if grupo:
            try:
                basededados.associar_dentes(grupo["id_grupo"], [int(d) for d in dentes])
            except DatabaseError:
                pass

    trab = basededados.obter_trabalho(id_trab)
    return Response(
        {"id": str(id_enc), "id_encomenda": id_enc, "trabalhos": [_trabalho_portal(trab, is_clinica=eh_cliente)]},
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def solicitacoes_view(request):
    eh_cliente = perms.is_cliente(request.user)
    clinica_id = perms.clinica_do_utilizador(request.user) if eh_cliente else None
    if request.method == "GET":
        return Response(basededados.listar_solicitacoes(id_clinica=clinica_id))

    id_trabalho = request.data.get("trabalhoId") or request.data.get("id_trabalho")
    tipo = (request.data.get("tipo") or "alteracao").strip()
    motivo = (request.data.get("motivo") or "").strip()
    if not id_trabalho or not motivo:
        return Response({"detail": "trabalhoId e motivo são obrigatórios."}, status=400)
    perfil = perms.obter_perfil(request.user) or {}
    row = basededados.inserir_solicitacao(
        id_trabalho=int(id_trabalho),
        tipo=tipo,
        motivo=motivo,
        id_medico=perfil.get("id_medico"),
    )
    return Response(row, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def solicitacao_decide_view(request, pk: int):
    if not perms.is_lab_user(request.user):
        return Response({"detail": "Sem permissão."}, status=status.HTTP_403_FORBIDDEN)
    decisao = (request.data.get("decisao") or request.data.get("estado") or "aprovada").strip()
    row = basededados.decidir_solicitacao(pk, decisao, request.user.id)
    if not row:
        return Response({"detail": "Solicitação não encontrada."}, status=404)
    return Response(row)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def mensagens_view(request):
    eh_cliente = perms.is_cliente(request.user)
    clinica_id = perms.clinica_do_utilizador(request.user) if eh_cliente else None
    if request.method == "GET":
        return Response(basededados.listar_mensagens(id_clinica=clinica_id))

    texto = (request.data.get("texto") or "").strip()
    if not texto:
        return Response({"detail": "texto é obrigatório."}, status=400)
    autor_nome = f"{request.user.first_name} {request.user.last_name}".strip() or request.user.username
    id_trabalho = request.data.get("trabalhoId") or request.data.get("id_trabalho")
    row = basededados.inserir_mensagem(
        autor_nome=autor_nome,
        texto=texto,
        autor_id=request.user.id,
        id_trabalho=int(id_trabalho) if id_trabalho else None,
        id_clinica=clinica_id or (int(request.data["clinicaId"]) if request.data.get("clinicaId") else None),
    )
    return Response(row, status=status.HTTP_201_CREATED)
