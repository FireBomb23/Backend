"""
O que é: Camada de integração (bridge) que adapta o schema PostgreSQL da app `lab` ao contrato JSON esperado pelo portal web e app mobile.
Para a defesa: Implementa o endpoint `bootstrap`, login por OMD+PIN, recuperação de password com hash SHA-256, pedidos multi-item com stored procedures e solicitações pós-entrega.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import date, datetime, time, timedelta, timezone as dt_timezone
from typing import Any

from django.contrib.auth.models import User
from django.core.exceptions import ObjectDoesNotExist
from django.core.files.storage import default_storage
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework import serializers, status, viewsets
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action, api_view, authentication_classes, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from . import db_procedures
from .models import (
    Clinica,
    ClinicaConfigPortal,
    CodigoRecuperacaoPassword,
    ContactoPublico,
    EtapaTrabalho,
    Ficheiro,
    GrupoDentes,
    Material,
    Medico,
    MedicoAcessoOmd,
    MensagemPortal,
    NewsletterSubscricao,
    NotaTrabalho,
    Notificacao,
    Paciente,
    SolicitacaoTrabalho,
    TipoTrabalho,
    Trabalho,
    Encomenda,
)
from .permissions import IsStaffLab, get_perfil, is_cliente, is_staff_lab
from .serializers import AuthUserSerializer
from .views import _notificar_clinica, _run_pg_call


DEFAULT_ETAPAS = [
    {"id": "et-1", "nome": "Digitalização / Modelo", "cor": "#4D5388", "ordem": 1, "ativa": True},
    {"id": "et-2", "nome": "Desenho CAD", "cor": "#68B8E8", "ordem": 2, "ativa": True},
    {"id": "et-3", "nome": "Fresagem / Sinterização", "cor": "#E4C524", "ordem": 3, "ativa": True},
    {"id": "et-4", "nome": "Acabamento e Glaze", "cor": "#5AC48B", "ordem": 4, "ativa": True},
]

DEFAULT_STAGE_NAMES = [
    ("Digitalização / Modelo", 1),
    ("Desenho CAD", 2),
    ("Fresagem / Sinterização", 3),
    ("Acabamento e Glaze", 4),
]


def _iso_dt(value: datetime | date | None) -> str:
    if value is None:
        return timezone.now().isoformat()
    if isinstance(value, datetime):
        if timezone.is_naive(value):
            return value.replace(tzinfo=dt_timezone.utc).isoformat()
        return value.isoformat()
    return datetime.combine(value, time(9, 0), tzinfo=dt_timezone.utc).isoformat()


def _parse_date_input(raw: Any) -> date | None:
    if raw in (None, ""):
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = str(raw).strip()
    dt = parse_datetime(text)
    if dt is not None:
        return dt.date()
    d = parse_date(text)
    if d is not None:
        return d
    raise serializers.ValidationError("Formato de data inválido.")


# Converte os estados da tabela `encomendas` da BD para os códigos esperados pelo portal frontend.
def _encomenda_to_portal_status(enc: Encomenda) -> str:
    mapping = {
        "Pendente": "em_avaliacao",
        "Em Produção": "aceite",
        "Concluída": "aceite",
        "Cancelada": "recusado",
    }
    return mapping.get(enc.estado, "em_avaliacao")


def _trabalho_to_portal_status(trab: Trabalho) -> str:
    estado = trab.estado
    if estado == "Standby":
        return "em_espera"
    if estado == "Concluído":
        return "concluido"
    if estado == "Entregue":
        return "entregue"
    if estado == "Cancelado":
        return "cancelado"
    if estado == "Recusado":
        return "recusado"
    if not trab.aceite and trab.encomenda.estado == "Pendente":
        return "em_avaliacao"
    if trab.percentagem_conclusao == 0 and not trab.colaborador_atual_id:
        return "por_iniciar"
    return "em_processamento"


def _serialize_portal_pedido(enc: Encomenda) -> dict[str, Any]:
    prazo_val = enc.data_prevista_entrega or enc.data_encomenda or timezone.now()
    return {
        "id": str(enc.id_encomenda),
        "referencia": f"PED-{enc.id_encomenda:04d}",
        "clinicaId": str(enc.medico.clinica_id),
        "medicoId": str(enc.medico_id),
        "paciente": enc.paciente.nome,
        "estado": _encomenda_to_portal_status(enc),
        "prazo": _iso_dt(prazo_val),
        "proximaConsulta": _iso_dt(enc.data_prevista_entrega) if enc.data_prevista_entrega else None,
        "criadoEm": _iso_dt(enc.data_encomenda),
        "aceiteEm": _iso_dt(enc.data_encomenda) if enc.estado in {"Em Produção", "Concluída"} else None,
        "aceitePor": None,
    }


# Serializa um trabalho para o portal; com `mask_for_clinic=True`, oculta etapas internas, técnico atribuído e esperas.
def _serialize_portal_trabalho(trab: Trabalho, *, mask_for_clinic: bool) -> dict[str, Any]:
    etapas_list = list(trab.etapas.all().order_by("ordem", "id_etapa"))
    done_records = []
    current_stage_id = ""
    for et in etapas_list:
        stage_key = f"et-{et.ordem}" if 1 <= et.ordem <= 4 else f"et-{et.id_etapa}"
        if et.estado == "Concluída":
            done_records.append(
                {
                    "etapaId": stage_key,
                    "iniciadoEm": _iso_dt(et.data_inicio or trab.data_inicio),
                    "concluidoEm": _iso_dt(et.data_fim or trab.data_conclusao),
                    "colaboradorId": str(et.colaborador_id) if et.colaborador_id else None,
                    "concluidoPorId": str(et.colaborador_id) if et.colaborador_id else None,
                }
            )
        elif not current_stage_id:
            current_stage_id = stage_key
    if not current_stage_id and etapas_list:
        last_et = etapas_list[-1]
        current_stage_id = f"et-{last_et.ordem}" if 1 <= last_et.ordem <= 4 else f"et-{last_et.id_etapa}"

    teeth_set: set[int] = set()
    for gd in trab.grupos_dentes.all():
        for gdd in gd.dentes_associados.all():
            teeth_set.add(gdd.dente.numero_fdi)
    teeth = [str(n) for n in sorted(teeth_set)]

    esperas = []
    if trab.motivo_standby and not mask_for_clinic:
        esperas.append(
            {
                "iniciadoEm": _iso_dt(trab.data_inicio),
                "motivo": trab.motivo_standby,
                "colaboradorId": str(trab.colaborador_atual_id) if trab.colaborador_atual_id else None,
                "concluidoEm": None,
            }
        )

    material_ids = [str(tm.material_id) for tm in trab.materiais_consumidos.all()]

    return {
        "id": str(trab.id_trabalho),
        "pedidoTrabalhoId": str(trab.encomenda_id),
        "referencia": f"PED-{trab.encomenda_id:04d}-T{trab.id_trabalho}",
        "tipoId": str(trab.tipo_trabalho_id),
        "estado": _trabalho_to_portal_status(trab),
        "etapaAtualId": "" if mask_for_clinic else current_stage_id,
        "etapas": [] if mask_for_clinic else done_records,
        "dentes": teeth,
        "materialClinica": False,
        "materialIds": material_ids,
        "material": trab.material or "",
        "atribuidoA": None if mask_for_clinic else (str(trab.colaborador_atual_id) if trab.colaborador_atual_id else None),
        "motivoEspera": trab.motivo_standby,
        "estadoAntesEspera": None,
        "esperas": esperas,
        "criadoEm": _iso_dt(trab.data_inicio or trab.encomenda.data_encomenda),
        "atualizadoEm": _iso_dt(trab.data_conclusao or trab.data_inicio or trab.encomenda.data_encomenda),
        "concluidoEm": _iso_dt(trab.data_conclusao) if trab.data_conclusao else None,
    }


def _notificar_staff(mensagem: str, trabalho: Trabalho | None = None) -> None:
    users = User.objects.filter(
        is_active=True,
        perfil__tipo_utilizador__in=["ADMIN", "COLABORADOR"],
    )
    for u in users:
        Notificacao.objects.create(user=u, trabalho=trabalho, mensagem=mensagem)


# Carrega todos os dados iniciais do portal numa só resposta, restringindo à clínica quando o utilizador é CLIENTE.
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def portal_bootstrap_view(request):
    user = request.user
    staff = is_staff_lab(user)
    clinica_user = is_cliente(user)
    if not (staff or clinica_user):
        raise PermissionDenied("Perfil de utilizador sem acesso ao portal.")

    perfil = get_perfil(user)
    clinica_id = perfil.clinica_id if clinica_user else None

    clinicas_qs = (
        Clinica.objects.select_related("config_portal").filter(id_clinica=clinica_id)
        if clinica_user
        else Clinica.objects.select_related("config_portal").all()
    )
    clinicas_data = []
    for c in clinicas_qs:
        try:
            cfg = c.config_portal
        except ObjectDoesNotExist:
            cfg = None
        clinicas_data.append(
            {
                "id": str(c.id_clinica),
                "nome": c.nome,
                "email": c.email or "",
                "morada": c.morada or "",
                "nif": c.nif,
                "faturacao": cfg.faturacao if cfg else "Mensal",
                "ativa": cfg.ativa if cfg else True,
                "validada": cfg.validada if cfg else True,
                "notificacoesAtivas": True,
            }
        )

    medicos_qs = (
        Medico.objects.select_related("acesso_omd").filter(clinica_id=clinica_id)
        if clinica_user
        else Medico.objects.select_related("acesso_omd").all()
    )
    medicos_data = []
    for m in medicos_qs:
        try:
            acesso = m.acesso_omd
        except ObjectDoesNotExist:
            acesso = None
        medicos_data.append(
            {
                "id": str(m.id_medico),
                "clinicaId": str(m.clinica_id),
                "nome": m.nome,
                "numeroOrdem": acesso.numero_ordem if acesso else "",
                "ativo": acesso.ativo if acesso else True,
                "especialidade": m.especialidade or "",
                "email": "",
                "telefone": m.contato or "",
            }
        )

    colaboradores_data = []
    if staff:
        staff_users = User.objects.select_related("perfil").filter(
            is_active=True,
            perfil__tipo_utilizador__in=["ADMIN", "COLABORADOR"],
        )
        for u in staff_users:
            is_adm = u.is_superuser or u.perfil.tipo_utilizador == "ADMIN"
            colaboradores_data.append(
                {
                    "id": str(u.id),
                    "nome": u.get_full_name().strip() or u.username,
                    "email": u.email,
                    "funcao": "admin" if is_adm else "tecnico",
                    "permissoes": ["trabalhos", "solicitacoes", "clientes", "configuracao"]
                    if is_adm
                    else ["trabalhos", "solicitacoes"],
                    "notificacoesAtivas": True,
                }
            )

    tipos_data = [
        {
            "id": str(t.id_tipo_trabalho),
            "grupoId": "grp-geral",
            "nome": t.designacao,
            "descricao": t.descricao or "",
            "etapaIds": ["et-1", "et-2", "et-3", "et-4"],
            "ativo": True,
        }
        for t in TipoTrabalho.objects.all()
    ]

    encomendas_qs = Encomenda.objects.select_related("medico", "paciente").all()
    if clinica_user:
        encomendas_qs = encomendas_qs.filter(medico__clinica_id=clinica_id)
    pedidos_data = [_serialize_portal_pedido(e) for e in encomendas_qs]

    trabalhos_qs = (
        Trabalho.objects.select_related("encomenda", "encomenda__medico", "tipo_trabalho")
        .prefetch_related("etapas", "grupos_dentes__dentes_associados__dente", "materiais_consumidos")
        .all()
    )
    if clinica_user:
        trabalhos_qs = trabalhos_qs.filter(encomenda__medico__clinica_id=clinica_id)
    trabalhos_data = [_serialize_portal_trabalho(t, mask_for_clinic=clinica_user) for t in trabalhos_qs]

    materiais_data = []
    if staff:
        materiais_data = [
            {
                "id": str(mat.id_material),
                "nome": mat.designacao,
                "unidade": mat.unidade_medida or "un",
                "stock": 10,
                "stockMinimo": 2,
                "lote": mat.lote or "",
            }
            for mat in Material.objects.all()
        ]

    sol_qs = SolicitacaoTrabalho.objects.select_related("trabalho", "trabalho__encomenda__medico").all()
    if clinica_user:
        sol_qs = sol_qs.filter(trabalho__encomenda__medico__clinica_id=clinica_id)
    solicitacoes_data = [
        {
            "id": str(s.id_solicitacao),
            "trabalhoId": str(s.trabalho_id),
            "tipo": s.tipo,
            "estado": s.estado,
            "motivo": s.motivo,
            "medicoId": str(s.medico_id),
            "termoAceiteEm": _iso_dt(s.termo_aceite_em),
            "termoVersao": s.termo_versao,
            "criadoEm": _iso_dt(s.data_criacao),
            "decididoPor": str(s.decidido_por_id) if s.decidido_por_id else None,
        }
        for s in sol_qs
    ]

    dest_id = str(clinica_id) if clinica_user else str(user.id)
    notif_qs = Notificacao.objects.select_related("trabalho").filter(user=user)
    notificacoes_data = [
        {
            "id": str(n.id_notificacao),
            "destinatarioId": dest_id,
            "titulo": "LabCD",
            "mensagem": n.mensagem,
            "lida": n.lida,
            "criadoEm": _iso_dt(n.data_criacao),
            "trabalhoId": str(n.trabalho_id) if n.trabalho_id else None,
            "pedidoTrabalhoId": str(n.trabalho.encomenda_id) if n.trabalho_id else None,
        }
        for n in notif_qs
    ]

    notas_qs = NotaTrabalho.objects.select_related("trabalho", "trabalho__encomenda__medico").all()
    if clinica_user:
        notas_qs = notas_qs.filter(trabalho__encomenda__medico__clinica_id=clinica_id, visivel_cliente=True)
    notas_data = [
        {
            "id": str(n.id_nota),
            "trabalhoId": str(n.trabalho_id),
            "autorId": str(n.autor_id),
            "conteudo": n.conteudo,
            "visivelClinica": n.visivel_cliente,
            "criadoEm": _iso_dt(n.data_criacao),
        }
        for n in notas_qs
    ]

    msgs_qs = MensagemPortal.objects.select_related("trabalho", "trabalho__encomenda__medico").all()
    if clinica_user:
        msgs_qs = msgs_qs.filter(
            Q(clinica_id=clinica_id)
            | Q(trabalho__encomenda__medico__clinica_id=clinica_id)
            | (Q(clinica__isnull=True) & Q(trabalho__isnull=True))
        )
    mensagens_data = [
        {
            "id": str(msg.id_mensagem),
            "autorId": str(msg.autor_id),
            "autorNome": msg.autor_nome,
            "texto": msg.texto,
            "criadoEm": _iso_dt(msg.data_criacao),
            "trabalhoId": str(msg.trabalho_id) if msg.trabalho_id else None,
        }
        for msg in msgs_qs
    ]

    fich_qs = Ficheiro.objects.select_related("trabalho", "trabalho__encomenda__medico").all()
    if clinica_user:
        fich_qs = fich_qs.filter(trabalho__encomenda__medico__clinica_id=clinica_id)
    ficheiros_data = []
    for f in fich_qs:
        size_kb = 0
        try:
            norm_path = db_procedures.normalize_media_path(f.caminho)
            if norm_path and default_storage.exists(norm_path):
                size_kb = max(1, default_storage.size(norm_path) // 1024)
        except Exception:
            pass
        ficheiros_data.append(
            {
                "id": str(f.id_ficheiro),
                "nome": f.nome,
                "trabalhoId": str(f.trabalho_id),
                "tamanhoKb": size_kb,
                "criadoEm": timezone.now().isoformat(),
                "downloadUrl": request.build_absolute_uri(f"/api/ficheiros/{f.id_ficheiro}/download/"),
            }
        )

    return Response(
        {
            "clinicas": clinicas_data,
            "medicos": medicos_data,
            "colaboradores": colaboradores_data,
            "grupos": [{"id": "grp-geral", "nome": "Laboratório", "ordem": 1, "ativo": True}],
            "etapas": [] if clinica_user else DEFAULT_ETAPAS,
            "tipos": tipos_data,
            "pedidosTrabalho": pedidos_data,
            "trabalhos": trabalhos_data,
            "materiais": materiais_data,
            "solicitacoes": solicitacoes_data,
            "notificacoes": notificacoes_data,
            "notas": notas_data,
            "mensagens": mensagens_data,
            "ficheiros": ficheiros_data,
        }
    )


# Autenticação rápida de médicos por cédula OMD (só dígitos) + PIN: liga o médico ao utilizador da clínica e emite Token.
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def omd_login_view(request):
    number = "".join(c for c in str(request.data.get("omd", "")) if c.isdigit())
    pin = str(request.data.get("pin", "")).strip()
    if not number or not pin:
        return Response({"detail": "Cédula OMD e PIN são obrigatórios."}, status=status.HTTP_400_BAD_REQUEST)

    acesso = next(
        (
            a
            for a in MedicoAcessoOmd.objects.select_related("medico", "medico__clinica").filter(ativo=True)
            if "".join(c for c in a.numero_ordem if c.isdigit()) == number and a.pin == pin
        ),
        None,
    )
    if not acesso:
        return Response({"detail": "Cédula OMD ou PIN incorretos."}, status=status.HTTP_401_UNAUTHORIZED)

    user = User.objects.filter(
        is_active=True,
        perfil__clinica_id=acesso.medico.clinica_id,
        perfil__tipo_utilizador="CLIENTE",
    ).first()
    if not user:
        return Response(
            {"detail": "A clínica deste médico não tem utilizador configurado."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    user.perfil.medico = acesso.medico
    user.perfil.save(update_fields=["medico"])
    token, _ = Token.objects.get_or_create(user=user)
    return Response({"token": token.key, "user": AuthUserSerializer(user).data})


# Recebe pedidos multi-item do portal, cria encomenda/trabalhos/dentes em transação atómica via stored procedures e gere aceitar/recusar.
class PortalWorkRequestViewSet(viewsets.ViewSet):
    authentication_classes = [TokenAuthentication, SessionAuthentication]

    def get_permissions(self):
        if self.action in {"accept", "reject"}:
            return [IsAuthenticated(), IsStaffLab()]
        return [IsAuthenticated()]

    def _base_queryset(self, user):
        qs = Encomenda.objects.select_related("medico", "paciente").all()
        if is_staff_lab(user):
            return qs
        if is_cliente(user):
            return qs.filter(medico__clinica_id=get_perfil(user).clinica_id)
        return qs.none()

    def list(self, request):
        return Response([_serialize_portal_pedido(e) for e in self._base_queryset(request.user)])

    def retrieve(self, request, pk=None):
        enc = self._base_queryset(request.user).filter(pk=pk).first()
        if not enc:
            return Response({"detail": "Pedido não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        return Response(_serialize_portal_pedido(enc))

    def create(self, request):
        user = request.user
        staff = is_staff_lab(user)
        clinica_user = is_cliente(user)
        if not (staff or clinica_user):
            raise PermissionDenied("Sem permissão para criar pedidos.")

        payload = request.data
        raw_medico_id = payload.get("medicoId") or payload.get("id_medico")
        try:
            medico = Medico.objects.get(pk=int(raw_medico_id))
        except (TypeError, ValueError, Medico.DoesNotExist):
            return Response({"medicoId": ["Médico inválido."]}, status=status.HTTP_400_BAD_REQUEST)

        if clinica_user and medico.clinica_id != get_perfil(user).clinica_id:
            return Response(
                {"medicoId": ["O médico selecionado não pertence a esta clínica."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        paciente_nome = str(payload.get("paciente") or "").strip()
        if not paciente_nome:
            return Response({"paciente": ["O paciente é obrigatório."]}, status=status.HTTP_400_BAD_REQUEST)

        data_prevista = _parse_date_input(payload.get("prazo") or payload.get("proximaConsulta"))
        notas = str(payload.get("notas") or "").strip()
        top_material = str(payload.get("material") or "").strip()

        raw_items = payload.get("itens", [])
        if isinstance(raw_items, str):
            try:
                raw_items = json.loads(raw_items)
            except json.JSONDecodeError:
                return Response({"itens": ["Formato inválido."]}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(raw_items, list) or not raw_items:
            return Response({"itens": ["Indique pelo menos um trabalho."]}, status=status.HTTP_400_BAD_REQUEST)

        parsed_items: list[tuple[TipoTrabalho, list[int], str]] = []
        for item in raw_items:
            if not isinstance(item, dict):
                return Response({"itens": ["Cada item deve ser um objeto."]}, status=status.HTTP_400_BAD_REQUEST)
            try:
                tipo = TipoTrabalho.objects.get(pk=int(item.get("tipoId")))
            except (TypeError, ValueError, TipoTrabalho.DoesNotExist):
                return Response({"itens": ["tipoId inválido."]}, status=status.HTTP_400_BAD_REQUEST)
            raw_teeth = item.get("dentes") or []
            if not isinstance(raw_teeth, list):
                return Response({"itens": ["dentes deve ser uma lista."]}, status=status.HTTP_400_BAD_REQUEST)
            try:
                teeth_ints = [int(str(d).strip()) for d in raw_teeth if str(d).strip()]
            except ValueError:
                return Response({"itens": ["Números FDI inválidos."]}, status=status.HTTP_400_BAD_REQUEST)
            mat = str(item.get("material") or top_material or "").strip()[:100]
            parsed_items.append((tipo, teeth_ints, mat))

        def _create_all():
            with transaction.atomic():
                paciente_obj = Paciente.objects.filter(nome=paciente_nome).first()
                if paciente_obj is None:
                    paciente_obj = Paciente.objects.create(nome=paciente_nome)

                first_tipo, first_teeth, first_mat = parsed_items[0]
                enc_id, first_trab_id = db_procedures.criar_encomenda_completa(
                    id_medico=medico.id_medico,
                    id_paciente=paciente_obj.id_paciente,
                    data_prevista=data_prevista,
                    obs=notas or None,
                    info_clinica=None,
                    id_tipo_trabalho=first_tipo.id_tipo_trabalho,
                    id_cor=None,
                    desc_trabalho=f"{first_tipo.designacao} - {paciente_obj.nome}",
                )
                encomenda = Encomenda.objects.get(pk=enc_id)
                if staff:
                    encomenda.estado = "Em Produção"
                    encomenda.save(update_fields=["estado"])

                first_trab = Trabalho.objects.get(pk=first_trab_id)
                upd_fields = []
                if first_mat:
                    first_trab.material = first_mat
                    upd_fields.append("material")
                if staff:
                    first_trab.aceite = True
                    upd_fields.append("aceite")
                if upd_fields:
                    first_trab.save(update_fields=upd_fields)

                if first_teeth:
                    grp = GrupoDentes.objects.create(designacao="Dentes selecionados", trabalho=first_trab)
                    db_procedures.associar_dentes(grp.id_grupo, first_teeth)

                created_trabs = [first_trab]
                for tipo, teeth_ints, mat in parsed_items[1:]:
                    trab = Trabalho.objects.create(
                        descricao=f"{tipo.designacao} - {paciente_obj.nome}",
                        material=mat or None,
                        data_inicio=date.today(),
                        encomenda=encomenda,
                        tipo_trabalho=tipo,
                        aceite=staff,
                    )
                    for nome_etapa, ordem in DEFAULT_STAGE_NAMES:
                        EtapaTrabalho.objects.create(designacao=nome_etapa, ordem=ordem, estado="Pendente", trabalho=trab)
                    if teeth_ints:
                        grp = GrupoDentes.objects.create(designacao="Dentes selecionados", trabalho=trab)
                        db_procedures.associar_dentes(grp.id_grupo, teeth_ints)
                    created_trabs.append(trab)

                if notas and created_trabs:
                    NotaTrabalho.objects.create(
                        trabalho=created_trabs[0],
                        autor=user,
                        conteudo=notas,
                        visivel_cliente=True,
                    )

                if clinica_user:
                    _notificar_staff(
                        f"Novo pedido PED-{encomenda.id_encomenda:04d} submetido por {medico.clinica.nome}.",
                        trabalho=created_trabs[0],
                    )
                return encomenda, created_trabs

        encomenda, created_trabs = _run_pg_call(_create_all)
        res_data = _serialize_portal_pedido(encomenda)
        res_data["trabalhos"] = [
            {
                "id": str(w.id_trabalho),
                "referencia": f"PED-{encomenda.id_encomenda:04d}-T{w.id_trabalho}",
            }
            for w in created_trabs
        ]
        return Response(res_data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        enc = self._base_queryset(request.user).filter(pk=pk).first()
        if not enc:
            return Response({"detail": "Pedido não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        with transaction.atomic():
            enc.estado = "Em Produção"
            enc.save(update_fields=["estado"])
            enc.trabalhos.update(aceite=True)
            _notificar_clinica(
                enc.medico.clinica_id,
                f"Pedido PED-{enc.id_encomenda:04d} foi aceite pelo laboratório.",
                trabalho=enc.trabalhos.first(),
            )
        return Response(_serialize_portal_pedido(enc))

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        enc = self._base_queryset(request.user).filter(pk=pk).first()
        if not enc:
            return Response({"detail": "Pedido não encontrado."}, status=status.HTTP_404_NOT_FOUND)

        def _reject():
            with transaction.atomic():
                db_procedures.cancelar_encomenda(enc.id_encomenda, "Recusado pelo laboratório")
                enc.trabalhos.update(estado="Recusado")
                _notificar_clinica(
                    enc.medico.clinica_id,
                    f"Pedido PED-{enc.id_encomenda:04d} foi recusado pelo laboratório.",
                    trabalho=enc.trabalhos.first(),
                )

        _run_pg_call(_reject)
        enc.refresh_from_db()
        return Response(_serialize_portal_pedido(enc))


# Gere pedidos de conserto, reabertura (apenas após entrega) ou cancelamento, com decisão atómica pelo laboratório.
class SolicitacaoViewSet(viewsets.ViewSet):
    authentication_classes = [TokenAuthentication, SessionAuthentication]

    def get_permissions(self):
        if self.action in {"decide"}:
            return [IsAuthenticated(), IsStaffLab()]
        return [IsAuthenticated()]

    def _base_queryset(self, user):
        qs = SolicitacaoTrabalho.objects.select_related("trabalho", "trabalho__encomenda__medico", "medico").all()
        if is_staff_lab(user):
            return qs
        if is_cliente(user):
            return qs.filter(trabalho__encomenda__medico__clinica_id=get_perfil(user).clinica_id)
        return qs.none()

    def _serialize(self, s: SolicitacaoTrabalho) -> dict[str, Any]:
        return {
            "id": str(s.id_solicitacao),
            "trabalhoId": str(s.trabalho_id),
            "tipo": s.tipo,
            "estado": s.estado,
            "motivo": s.motivo,
            "medicoId": str(s.medico_id),
            "termoAceiteEm": _iso_dt(s.termo_aceite_em),
            "termoVersao": s.termo_versao,
            "criadoEm": _iso_dt(s.data_criacao),
            "decididoPor": str(s.decidido_por_id) if s.decidido_por_id else None,
        }

    def list(self, request):
        return Response([self._serialize(s) for s in self._base_queryset(request.user)])

    def retrieve(self, request, pk=None):
        sol = self._base_queryset(request.user).filter(pk=pk).first()
        if not sol:
            return Response({"detail": "Solicitação não encontrada."}, status=status.HTTP_404_NOT_FOUND)
        return Response(self._serialize(sol))

    def create(self, request):
        user = request.user
        if not (is_staff_lab(user) or is_cliente(user)):
            raise PermissionDenied("Sem permissão.")

        raw_trab_id = request.data.get("trabalhoId") or request.data.get("id_trabalho")
        try:
            trabalho = Trabalho.objects.select_related("encomenda", "encomenda__medico").get(pk=int(raw_trab_id))
        except (TypeError, ValueError, Trabalho.DoesNotExist):
            return Response({"trabalhoId": ["Trabalho inválido."]}, status=status.HTTP_400_BAD_REQUEST)

        if is_cliente(user) and trabalho.encomenda.medico.clinica_id != get_perfil(user).clinica_id:
            raise PermissionDenied("Sem acesso a este trabalho.")

        tipo = str(request.data.get("tipo") or "").strip()
        if tipo not in {"conserto", "reabertura", "cancelamento"}:
            return Response({"tipo": ["Tipo inválido (conserto, reabertura ou cancelamento)."]}, status=400)

        motivo = str(request.data.get("motivo") or "").strip()
        if not motivo:
            return Response({"motivo": ["A solicitação exige uma nota com o motivo."]}, status=400)

        if tipo in {"reabertura", "conserto"} and trabalho.estado != "Entregue":
            return Response(
                {"detail": "Reabertura e conserto só podem ser solicitados para trabalhos Entregues."},
                status=400,
            )

        perfil = get_perfil(user)
        clinica_id = trabalho.encomenda.medico.clinica_id
        medico = None
        raw_med_id = request.data.get("medicoId")
        if raw_med_id:
            try:
                medico = Medico.objects.filter(pk=int(raw_med_id), clinica_id=clinica_id).first()
            except (TypeError, ValueError):
                medico = None
        if medico is None and perfil and perfil.medico_id:
            medico = Medico.objects.filter(pk=perfil.medico_id, clinica_id=clinica_id).first()
        if medico is None:
            medico = trabalho.encomenda.medico

        termo_versao = str(request.data.get("termoVersao") or "2026.1").strip()[:40]
        with transaction.atomic():
            sol = SolicitacaoTrabalho.objects.create(
                trabalho=trabalho,
                medico=medico,
                tipo=tipo,
                estado="pendente",
                motivo=motivo,
                termo_versao=termo_versao or "2026.1",
            )
            _notificar_staff(
                f"Nova solicitação de {tipo} no trabalho PED-{trabalho.encomenda_id:04d}-T{trabalho.id_trabalho}: {motivo}",
                trabalho=trabalho,
            )
        return Response(self._serialize(sol), status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def decide(self, request, pk=None):
        sol = self._base_queryset(request.user).filter(pk=pk).first()
        if not sol:
            return Response({"detail": "Solicitação não encontrada."}, status=status.HTTP_404_NOT_FOUND)
        if sol.estado != "pendente":
            return Response({"detail": "Esta solicitação já foi decidida."}, status=status.HTTP_400_BAD_REQUEST)

        decision = request.data.get("aceite")
        if not isinstance(decision, bool):
            return Response({"aceite": ["Este campo deve ser booleano."]}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            sol.estado = "aceite" if decision else "recusada"
            sol.decidido_por = request.user
            sol.save(update_fields=["estado", "decidido_por"])

            trabalho = sol.trabalho
            if decision:
                if sol.tipo == "cancelamento":
                    trabalho.estado = "Cancelado"
                    trabalho.save(update_fields=["estado"])
                else:
                    trabalho.estado = "Em Curso"
                    trabalho.percentagem_conclusao = 0
                    trabalho.data_conclusao = None
                    trabalho.motivo_standby = None
                    trabalho.aceite = True
                    trabalho.save(
                        update_fields=[
                            "estado",
                            "percentagem_conclusao",
                            "data_conclusao",
                            "motivo_standby",
                            "aceite",
                        ]
                    )
                    trabalho.etapas.update(estado="Pendente", data_inicio=None, data_fim=None)

            _notificar_clinica(
                trabalho.encomenda.medico.clinica_id,
                f"A solicitação de {sol.tipo} para PED-{trabalho.encomenda_id:04d}-T{trabalho.id_trabalho} foi {sol.estado}.",
                trabalho=trabalho,
            )
        return Response(self._serialize(sol))


# Mensagens entre clínica e laboratório, isoladas para que cada clínica só aceda às suas conversas.
class MensagemViewSet(viewsets.ViewSet):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def _base_queryset(self, user):
        qs = MensagemPortal.objects.select_related("trabalho", "trabalho__encomenda__medico", "clinica").all()
        if is_staff_lab(user):
            return qs
        if is_cliente(user):
            clinica_id = get_perfil(user).clinica_id
            return qs.filter(
                Q(clinica_id=clinica_id)
                | Q(trabalho__encomenda__medico__clinica_id=clinica_id)
                | (Q(clinica__isnull=True) & Q(trabalho__isnull=True))
            )
        return qs.none()

    def _serialize(self, msg: MensagemPortal) -> dict[str, Any]:
        return {
            "id": str(msg.id_mensagem),
            "autorId": str(msg.autor_id),
            "autorNome": msg.autor_nome,
            "texto": msg.texto,
            "criadoEm": _iso_dt(msg.data_criacao),
            "trabalhoId": str(msg.trabalho_id) if msg.trabalho_id else None,
        }

    def list(self, request):
        return Response([self._serialize(m) for m in self._base_queryset(request.user)])

    def retrieve(self, request, pk=None):
        msg = self._base_queryset(request.user).filter(pk=pk).first()
        if not msg:
            return Response({"detail": "Mensagem não encontrada."}, status=status.HTTP_404_NOT_FOUND)
        return Response(self._serialize(msg))

    def create(self, request):
        user = request.user
        if not (is_staff_lab(user) or is_cliente(user)):
            raise PermissionDenied("Sem permissão para enviar mensagens.")

        texto = str(request.data.get("texto") or "").strip()
        if not texto:
            return Response({"texto": ["A mensagem não pode estar vazia."]}, status=status.HTTP_400_BAD_REQUEST)

        perfil = get_perfil(user)
        trabalho = None
        raw_trab_id = request.data.get("trabalhoId") or request.data.get("id_trabalho")
        if raw_trab_id not in (None, ""):
            try:
                trabalho = Trabalho.objects.select_related("encomenda", "encomenda__medico").get(pk=int(raw_trab_id))
            except (TypeError, ValueError, Trabalho.DoesNotExist):
                return Response({"trabalhoId": ["Trabalho inválido."]}, status=status.HTTP_400_BAD_REQUEST)
            if is_cliente(user) and trabalho.encomenda.medico.clinica_id != perfil.clinica_id:
                raise PermissionDenied("Sem acesso a este trabalho.")

        clinica_obj = None
        if trabalho is not None:
            clinica_obj = trabalho.encomenda.medico.clinica
        elif is_cliente(user):
            clinica_obj = perfil.clinica

        if is_cliente(user) and perfil.clinica:
            autor_nome = perfil.clinica.nome
        else:
            autor_nome = user.get_full_name().strip() or user.username

        msg = MensagemPortal.objects.create(
            autor=user,
            autor_nome=autor_nome[:160],
            texto=texto,
            trabalho=trabalho,
            clinica=clinica_obj,
        )
        return Response(self._serialize(msg), status=status.HTTP_201_CREATED)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def public_contact_view(request):
    nome = str(request.data.get("nome") or "").strip()
    email = str(request.data.get("email") or "").strip()
    assunto = str(request.data.get("assunto") or "Outro").strip() or "Outro"
    mensagem = str(request.data.get("mensagem") or "").strip()

    if not nome:
        return Response({"nome": ["Indique o seu nome ou o nome da clínica."]}, status=400)
    if not email or "@" not in email:
        return Response({"email": ["Introduza um email válido."]}, status=400)
    if not mensagem:
        return Response({"mensagem": ["Descreva brevemente o trabalho ou pedido."]}, status=400)

    contacto = ContactoPublico.objects.create(
        nome=nome[:160],
        email=email[:254],
        assunto=assunto[:120],
        mensagem=mensagem,
    )
    send_mail(
        subject=f"[LAB CD] Contacto: {contacto.assunto}",
        message=f"Nome: {contacto.nome}\nEmail: {contacto.email}\n\n{contacto.mensagem}",
        from_email=None,
        recipient_list=["geral@laboratoriocatarinadomingos.pt"],
        fail_silently=True,
    )
    return Response(
        {
            "detail": "Pedido registado. A equipa do laboratório responde por email em dia útil.",
            "id": str(contacto.id_contacto),
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def public_newsletter_view(request):
    email = str(request.data.get("email") or "").strip().lower()
    consent = bool(request.data.get("consentimento", False))
    if not email or "@" not in email:
        return Response({"email": ["Introduza um email válido."]}, status=400)
    if not consent:
        return Response({"consentimento": ["Confirme a autorização de comunicações antes de subscrever."]}, status=400)

    existing = NewsletterSubscricao.objects.filter(email__iexact=email).first()
    if existing:
        existing.email = email
        existing.consentimento = True
        existing.save(update_fields=["email", "consentimento"])
    else:
        NewsletterSubscricao.objects.create(email=email, consentimento=True)

    return Response({"detail": "Subscrição registada com sucesso."}, status=status.HTTP_201_CREATED)


# Gera código de 6 caracteres (expira em 15 min), guarda apenas o hash SHA-256 na BD e envia por email sem expor se a conta existe.
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def password_reset_request_view(request):
    email = str(request.data.get("email") or "").strip().lower()
    if not email or "@" not in email:
        return Response({"email": ["Introduza um email válido."]}, status=400)

    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if user:
        CodigoRecuperacaoPassword.objects.filter(user=user, usado=False).update(usado=True)
        code = secrets.token_hex(3).upper()
        CodigoRecuperacaoPassword.objects.create(
            user=user,
            code_hash=hashlib.sha256(code.encode("utf-8")).hexdigest(),
            expira_em=timezone.now() + timedelta(minutes=15),
        )
        send_mail(
            subject="[LAB CD] Código de recuperação de acesso",
            message=f"O seu código de recuperação (válido por 15 minutos) é: {code}",
            from_email=None,
            recipient_list=[user.email],
            fail_silently=True,
        )

    return Response(
        {"detail": "Se o email existir na plataforma, foi enviado um código de recuperação."},
        status=status.HTTP_200_OK,
    )


# Confirma o código via hash SHA-256 dentro da validade, atualiza a palavra-passe e invalida tokens de sessão anteriores.
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def password_reset_confirm_view(request):
    email = str(request.data.get("email") or "").strip().lower()
    code = str(request.data.get("codigo") or request.data.get("code") or request.data.get("token") or "").strip().upper()
    password = str(request.data.get("password") or request.data.get("nova") or request.data.get("new_password") or "")

    if not email or not code:
        return Response({"detail": "Email e código de recuperação são obrigatórios."}, status=400)
    if len(password) < 8:
        return Response({"password": ["A palavra-passe deve ter pelo menos 8 caracteres."]}, status=400)

    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if not user:
        return Response({"detail": "Código inválido ou expirado."}, status=400)

    code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
    reset_obj = (
        CodigoRecuperacaoPassword.objects.filter(
            user=user,
            code_hash=code_hash,
            usado=False,
            expira_em__gte=timezone.now(),
        )
        .order_by("-id_codigo")
        .first()
    )
    if not reset_obj:
        return Response({"detail": "Código inválido ou expirado."}, status=400)

    user.set_password(password)
    user.save(update_fields=["password"])
    reset_obj.usado = True
    reset_obj.save(update_fields=["usado"])
    Token.objects.filter(user=user).delete()

    return Response({"detail": "Palavra-passe alterada com sucesso."}, status=status.HTTP_200_OK)
