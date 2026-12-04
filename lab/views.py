"""
O que é: ViewSets e endpoints REST principais da app `lab` (CRUDs, fluxo de produção, autenticação por Token e vistas SQL).
Para a defesa: Centraliza o controlo de acessos por perfil (Staff Lab vs Clínica), envolve escritas em transações atómicas, traduz erros de triggers/procedures PostgreSQL em HTTP 400 e protege downloads contra path traversal.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from django.conf import settings
from django.contrib.auth import authenticate, logout
from django.contrib.auth.models import User
from django.core.files.storage import default_storage
from django.db import DataError, IntegrityError, InternalError, ProgrammingError, transaction
from django.db.models import Q
from django.http import FileResponse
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
    Cor,
    Dente,
    Encomenda,
    EtapaEncomenda,
    EtapaTrabalho,
    Ficheiro,
    Fotografia,
    GrupoDentes,
    HistoricoAlteracao,
    Material,
    Medico,
    NotaTrabalho,
    Notificacao,
    Paciente,
    PerfilUtilizador,
    TipoTrabalho,
    Trabalho,
    TrabalhoMaterial,
)
from .permissions import (
    IsAdminLab,
    IsStaffLab,
    IsStaffLabOrReadOnly,
    get_perfil,
    is_cliente,
    is_staff_lab,
)
from .serializers import (
    AssociarDentesSerializer,
    AuthUserSerializer,
    ClinicaSerializer,
    CorSerializer,
    CriarEncomendaCompletaSerializer,
    DenteSerializer,
    EncomendaSerializer,
    EtapaEncomendaSerializer,
    EtapaTrabalhoSerializer,
    FicheiroSerializer,
    FotografiaSerializer,
    GrupoDentesSerializer,
    HistoricoAlteracaoSerializer,
    MaterialSerializer,
    MedicoSerializer,
    NotaTrabalhoSerializer,
    NotificacaoSerializer,
    PacienteSerializer,
    PerfilUtilizadorSerializer,
    RegistarUtilizadorSerializer,
    TipoTrabalhoSerializer,
    TrabalhoMaterialSerializer,
    TrabalhoSerializer,
)


def _is_pg_validation_error(exc: Exception) -> bool:
    """Identifica erros de constraints ou RAISE EXCEPTION (SQLSTATE P0001) do PostgreSQL."""
    if isinstance(exc, (DataError, IntegrityError, InternalError)):
        return True
    if isinstance(exc, ProgrammingError):
        return getattr(getattr(exc, "__cause__", None), "sqlstate", None) == "P0001"
    return False


def _run_pg_call(fn):
    """Executa operação PostgreSQL convertendo erros de trigger/SP em HTTP 400."""
    try:
        return fn()
    except (DataError, IntegrityError, InternalError, ProgrammingError) as exc:
        if not _is_pg_validation_error(exc):
            raise
        raise serializers.ValidationError({"detail": db_procedures.extract_pg_error(exc)}) from exc


# Garante que o download nunca sai da pasta MEDIA_ROOT (proteção contra path traversal).
def _safe_media_download(rel_path: str, filename: str | None = None):
    norm_path = db_procedures.normalize_media_path(rel_path)
    if not norm_path:
        return Response({"detail": "Ficheiro não encontrado."}, status=status.HTTP_404_NOT_FOUND)
    base_root = Path(getattr(default_storage, "location", settings.MEDIA_ROOT)).resolve()
    candidate = (base_root / norm_path).resolve()
    if not candidate.is_relative_to(base_root) or not default_storage.exists(norm_path):
        return Response({"detail": "Ficheiro não encontrado."}, status=status.HTTP_404_NOT_FOUND)
    return FileResponse(default_storage.open(norm_path, "rb"), as_attachment=True, filename=filename or candidate.name)


# Base comum para ViewSets: autentica por Token/Sessão, envolve escritas em `transaction.atomic()` e converte erros SQL da BD em HTTP 400.
class PgSafeModelViewSet(viewsets.ModelViewSet):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def handle_exception(self, exc):
        if _is_pg_validation_error(exc):
            return Response({"detail": db_procedures.extract_pg_error(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return super().handle_exception(exc)

    def perform_create(self, serializer):
        with transaction.atomic():
            serializer.save()

    def perform_update(self, serializer):
        with transaction.atomic():
            serializer.save()

    def perform_destroy(self, instance):
        with transaction.atomic():
            instance.delete()


def _notificar_clinica(clinica_id: int, mensagem: str, trabalho: Trabalho | None = None) -> None:
    users = User.objects.filter(
        is_active=True,
        perfil__tipo_utilizador="CLIENTE",
        perfil__clinica_id=clinica_id,
    )
    for u in users:
        Notificacao.objects.create(user=u, trabalho=trabalho, mensagem=mensagem)


class ClinicaViewSet(PgSafeModelViewSet):
    queryset = Clinica.objects.select_related("config_portal").all()
    serializer_class = ClinicaSerializer
    permission_classes = [IsAuthenticated, IsStaffLabOrReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_staff_lab(self.request.user):
            return qs
        if is_cliente(self.request.user):
            return qs.filter(id_clinica=get_perfil(self.request.user).clinica_id)
        return qs.none()

    def perform_create(self, serializer):
        with transaction.atomic():
            clinica = serializer.save()
            ClinicaConfigPortal.objects.get_or_create(clinica=clinica)

    def perform_update(self, serializer):
        with transaction.atomic():
            clinica = serializer.save()
            data = self.request.data
            if any(k in data for k in ("ativa", "validada", "faturacao")):
                cfg, _ = ClinicaConfigPortal.objects.get_or_create(clinica=clinica)
                changed = []
                if "ativa" in data:
                    cfg.ativa = bool(data["ativa"])
                    changed.append("ativa")
                if "validada" in data:
                    cfg.validada = bool(data["validada"])
                    changed.append("validada")
                if "faturacao" in data:
                    cfg.faturacao = str(data["faturacao"])
                    changed.append("faturacao")
                if changed:
                    cfg.save(update_fields=changed)


class MedicoViewSet(PgSafeModelViewSet):
    queryset = Medico.objects.select_related("clinica").all()
    serializer_class = MedicoSerializer
    permission_classes = [IsAuthenticated, IsStaffLabOrReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_staff_lab(self.request.user):
            return qs
        if is_cliente(self.request.user):
            return qs.filter(clinica_id=get_perfil(self.request.user).clinica_id)
        return qs.none()


class PacienteViewSet(PgSafeModelViewSet):
    queryset = Paciente.objects.all()
    serializer_class = PacienteSerializer

    def get_permissions(self):
        if self.action in {"update", "partial_update", "destroy"}:
            return [IsAuthenticated(), IsStaffLab()]
        return [IsAuthenticated()]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_staff_lab(self.request.user):
            return qs
        if is_cliente(self.request.user):
            clinica_id = get_perfil(self.request.user).clinica_id
            return qs.filter(
                Q(encomendas__medico__clinica_id=clinica_id) | Q(encomendas__isnull=True)
            ).distinct()
        return qs.none()

    def create(self, request, *args, **kwargs):
        if not (is_staff_lab(request.user) or is_cliente(request.user)):
            raise PermissionDenied("Sem permissão para registar pacientes.")
        return super().create(request, *args, **kwargs)


class TipoTrabalhoViewSet(PgSafeModelViewSet):
    queryset = TipoTrabalho.objects.all()
    serializer_class = TipoTrabalhoSerializer
    permission_classes = [IsAuthenticated, IsStaffLabOrReadOnly]


class MaterialViewSet(PgSafeModelViewSet):
    queryset = Material.objects.all()
    serializer_class = MaterialSerializer
    permission_classes = [IsAuthenticated, IsStaffLabOrReadOnly]


class CorViewSet(PgSafeModelViewSet):
    queryset = Cor.objects.all()
    serializer_class = CorSerializer
    permission_classes = [IsAuthenticated, IsStaffLabOrReadOnly]


class DenteViewSet(PgSafeModelViewSet):
    queryset = Dente.objects.all()
    serializer_class = DenteSerializer
    permission_classes = [IsAuthenticated, IsStaffLabOrReadOnly]


class PerfilUtilizadorViewSet(PgSafeModelViewSet):
    queryset = PerfilUtilizador.objects.select_related("user", "clinica", "medico").all()
    serializer_class = PerfilUtilizadorSerializer
    permission_classes = [IsAuthenticated, IsAdminLab]


# Gestão de encomendas: clínicas só veem/criam para os seus médicos; criação completa e cancelamento delegam em stored procedures.
class EncomendaViewSet(PgSafeModelViewSet):
    queryset = Encomenda.objects.select_related("medico", "medico__clinica", "paciente").all()
    serializer_class = EncomendaSerializer

    def get_permissions(self):
        if self.action in {"update", "partial_update", "destroy", "cancelar"}:
            return [IsAuthenticated(), IsStaffLab()]
        return [IsAuthenticated()]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_staff_lab(self.request.user):
            return qs
        if is_cliente(self.request.user):
            return qs.filter(medico__clinica_id=get_perfil(self.request.user).clinica_id)
        return qs.none()

    def perform_create(self, serializer):
        user = self.request.user
        if not (is_staff_lab(user) or is_cliente(user)):
            raise PermissionDenied("Sem permissão para criar encomendas.")
        if is_cliente(user):
            clinica_id = get_perfil(user).clinica_id
            if serializer.validated_data["medico"].clinica_id != clinica_id:
                raise PermissionDenied("O médico selecionado não pertence à sua clínica.")
        with transaction.atomic():
            serializer.save()

    # Invoca `sp_criar_encomenda_completa` no PostgreSQL para criar encomenda, trabalho e etapas iniciais numa só chamada.
    @action(detail=False, methods=["post"], url_path="criar-completa")
    def criar_completa(self, request):
        if not (is_staff_lab(request.user) or is_cliente(request.user)):
            raise PermissionDenied("Sem permissão para criar encomendas.")

        ser = CriarEncomendaCompletaSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        vd = ser.validated_data

        if is_cliente(request.user):
            clinica_id = get_perfil(request.user).clinica_id
            if vd["id_medico"].clinica_id != clinica_id:
                raise PermissionDenied("O médico selecionado não pertence à sua clínica.")

        enc_id, trab_id = _run_pg_call(
            lambda: db_procedures.criar_encomenda_completa(
                id_medico=vd["id_medico"].id_medico,
                id_paciente=vd["id_paciente"].id_paciente,
                data_prevista=vd.get("data_prevista_entrega"),
                obs=vd.get("observacoes"),
                info_clinica=vd.get("informacoes_clinicas"),
                id_tipo_trabalho=vd["id_tipo_trabalho"].id_tipo_trabalho,
                id_cor=vd["id_cor"].id_cor if vd.get("id_cor") else None,
                desc_trabalho=vd.get("descricao_trabalho") or "",
            )
        )

        encomenda = Encomenda.objects.get(pk=enc_id)
        trabalho = Trabalho.objects.get(pk=trab_id)
        return Response(
            {
                "encomenda": EncomendaSerializer(encomenda, context={"request": request}).data,
                "trabalho": TrabalhoSerializer(trabalho, context={"request": request}).data,
                "etapas_encomenda": EtapaEncomendaSerializer(encomenda.etapas.all(), many=True).data,
                "etapas_trabalho": EtapaTrabalhoSerializer(trabalho.etapas.all(), many=True).data,
            },
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        obj = self.get_object()
        motivo = str(request.data.get("motivo") or "").strip()
        if not motivo:
            return Response({"motivo": ["Indique o motivo do cancelamento."]}, status=status.HTTP_400_BAD_REQUEST)
        _run_pg_call(lambda: db_procedures.cancelar_encomenda(obj.id_encomenda, motivo))
        obj.refresh_from_db()
        return Response(EncomendaSerializer(obj, context={"request": request}).data)

    @action(detail=True, methods=["get"])
    def historico(self, request, pk=None):
        obj = self.get_object()
        serializer = HistoricoAlteracaoSerializer(obj.historico.all(), many=True)
        return Response(serializer.data)


# Gestão de trabalhos e ações de produção (aceitar, avançar etapa, progresso, standby/retomar, atribuir e entregar).
class TrabalhoViewSet(PgSafeModelViewSet):
    queryset = (
        Trabalho.objects.select_related("encomenda", "encomenda__medico", "tipo_trabalho", "cor", "colaborador_atual")
        .prefetch_related("etapas")
        .all()
    )
    serializer_class = TrabalhoSerializer

    def get_permissions(self):
        if self.action in {"list", "retrieve", "dentes"}:
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsStaffLab()]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_staff_lab(self.request.user):
            return qs
        if is_cliente(self.request.user):
            return qs.filter(encomenda__medico__clinica_id=get_perfil(self.request.user).clinica_id)
        return qs.none()

    @action(detail=True, methods=["post"])
    def aceitar(self, request, pk=None):
        obj = self.get_object()
        obj.aceite = True
        update_fields = ["aceite"]
        if "data_limite" in request.data:
            obj.data_limite = request.data.get("data_limite") or None
            update_fields.append("data_limite")
        if "colaborador_atual_id" in request.data:
            col_id = request.data.get("colaborador_atual_id")
            if col_id is not None:
                col = User.objects.filter(pk=col_id).first()
                if not col:
                    return Response({"colaborador_atual_id": ["Colaborador inválido."]}, status=400)
                obj.colaborador_atual = col
            else:
                obj.colaborador_atual = None
            update_fields.append("colaborador_atual")
        with transaction.atomic():
            obj.save(update_fields=update_fields)
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"], url_path="avancar-etapa")
    def avancar_etapa(self, request, pk=None):
        obj = self.get_object()
        _run_pg_call(lambda: db_procedures.avancar_etapa_trabalho(obj.id_trabalho))
        obj.refresh_from_db()
        obj.encomenda.refresh_from_db()
        return Response(
            {
                "trabalho": self.get_serializer(obj).data,
                "encomenda_estado": obj.encomenda.estado,
            }
        )

    @action(detail=True, methods=["post"])
    def progresso(self, request, pk=None):
        obj = self.get_object()
        raw_perc = request.data.get("percentagem", request.data.get("percentagem_conclusao"))
        try:
            percentagem = int(raw_perc)
        except (TypeError, ValueError):
            return Response({"percentagem": ["Indique um valor inteiro entre 0 e 100."]}, status=400)
        if not 0 <= percentagem <= 100:
            return Response({"percentagem": ["A percentagem tem de estar entre 0 e 100."]}, status=400)
        _run_pg_call(lambda: db_procedures.atualizar_progresso_trabalho(obj.id_trabalho, percentagem))
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def standby(self, request, pk=None):
        obj = self.get_object()
        motivo = str(request.data.get("motivo_standby") or request.data.get("motivo") or "").strip()
        if not motivo:
            return Response({"motivo_standby": ["Indique o motivo de standby."]}, status=400)
        obj.estado = "Standby"
        obj.motivo_standby = motivo
        with transaction.atomic():
            obj.save(update_fields=["estado", "motivo_standby"])
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def retomar(self, request, pk=None):
        obj = self.get_object()
        obj.estado = "Em Curso"
        obj.motivo_standby = None
        with transaction.atomic():
            obj.save(update_fields=["estado", "motivo_standby"])
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def atribuir(self, request, pk=None):
        obj = self.get_object()
        col_id = request.data.get("colaborador_atual_id")
        if col_id is not None:
            col = User.objects.filter(pk=col_id).first()
            if not col:
                return Response({"colaborador_atual_id": ["Colaborador inválido."]}, status=400)
            obj.colaborador_atual = col
        else:
            obj.colaborador_atual = None
        with transaction.atomic():
            obj.save(update_fields=["colaborador_atual"])
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["get"])
    def dentes(self, request, pk=None):
        obj = self.get_object()
        return Response(
            {
                "id_trabalho": obj.id_trabalho,
                "dentes": db_procedures.dentes_do_trabalho(obj.id_trabalho),
            }
        )

    @action(detail=True, methods=["post"])
    def advance(self, request, pk=None):
        obj = self.get_object()
        if "atribuidoA" in request.data:
            raw_assigned = request.data.get("atribuidoA")
            if raw_assigned is None or str(raw_assigned).strip() == "":
                obj.colaborador_atual = None
                obj.save(update_fields=["colaborador_atual"])
            else:
                try:
                    col = User.objects.filter(pk=int(raw_assigned)).first()
                except (TypeError, ValueError):
                    return Response({"atribuidoA": ["Colaborador inválido."]}, status=400)
                if not col:
                    return Response({"atribuidoA": ["Colaborador inválido."]}, status=400)
                obj.colaborador_atual = col
                obj.save(update_fields=["colaborador_atual"])

        _run_pg_call(lambda: db_procedures.avancar_etapa_trabalho(obj.id_trabalho))
        obj.refresh_from_db()
        obj.encomenda.refresh_from_db()
        if obj.estado == "Concluído":
            _notificar_clinica(
                obj.encomenda.medico.clinica_id,
                f"Trabalho PED-{obj.encomenda_id:04d}-T{obj.id_trabalho} foi concluído pelo laboratório.",
                trabalho=obj,
            )
        return Response(
            {
                "trabalho": self.get_serializer(obj).data,
                "encomenda_estado": obj.encomenda.estado,
            }
        )

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        obj = self.get_object()
        raw_col = (
            request.data.get("colaboradorId")
            if "colaboradorId" in request.data
            else request.data.get("atribuidoA", request.data.get("colaborador_atual_id"))
        )
        if raw_col is None or str(raw_col).strip() == "":
            obj.colaborador_atual = None
        else:
            try:
                col = User.objects.filter(pk=int(raw_col)).first()
            except (TypeError, ValueError):
                return Response({"colaboradorId": ["Colaborador inválido."]}, status=400)
            if not col:
                return Response({"colaboradorId": ["Colaborador inválido."]}, status=400)
            obj.colaborador_atual = col
        with transaction.atomic():
            obj.save(update_fields=["colaborador_atual"])
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def hold(self, request, pk=None):
        return self.standby(request, pk=pk)

    @action(detail=True, methods=["post"])
    def resume(self, request, pk=None):
        return self.retomar(request, pk=pk)

    @action(detail=True, methods=["post"])
    def deliver(self, request, pk=None):
        obj = self.get_object()
        with transaction.atomic():
            obj.estado = "Entregue"
            obj.percentagem_conclusao = 100
            obj.data_conclusao = date.today()
            obj.save(update_fields=["estado", "percentagem_conclusao", "data_conclusao"])

            enc = obj.encomenda
            if not enc.trabalhos.exclude(estado__in=["Concluído", "Entregue"]).exists():
                enc.estado = "Concluída"
                enc.data_entrega = date.today()
                enc.save(update_fields=["estado", "data_entrega"])

            _notificar_clinica(
                enc.medico.clinica_id,
                f"Trabalho PED-{enc.id_encomenda:04d}-T{obj.id_trabalho} foi marcado como entregue.",
                trabalho=obj,
            )
        return Response(self.get_serializer(obj).data)


class GrupoDentesViewSet(PgSafeModelViewSet):
    queryset = GrupoDentes.objects.select_related("trabalho", "material", "cor").all()
    serializer_class = GrupoDentesSerializer
    permission_classes = [IsAuthenticated, IsStaffLabOrReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_staff_lab(self.request.user):
            return qs
        if is_cliente(self.request.user):
            return qs.filter(trabalho__encomenda__medico__clinica_id=get_perfil(self.request.user).clinica_id)
        return qs.none()

    @action(detail=True, methods=["post"], url_path="associar-dentes")
    def associar_dentes(self, request, pk=None):
        obj = self.get_object()
        ser = AssociarDentesSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        _run_pg_call(lambda: db_procedures.associar_dentes(obj.id_grupo, ser.validated_data["numeros_fdi"]))
        return Response(self.get_serializer(obj).data)


class TrabalhoMaterialViewSet(PgSafeModelViewSet):
    queryset = TrabalhoMaterial.objects.select_related("trabalho", "material").all()
    serializer_class = TrabalhoMaterialSerializer
    permission_classes = [IsAuthenticated, IsStaffLabOrReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_staff_lab(self.request.user):
            return qs
        if is_cliente(self.request.user):
            return qs.filter(trabalho__encomenda__medico__clinica_id=get_perfil(self.request.user).clinica_id)
        return qs.none()


class EtapaEncomendaViewSet(PgSafeModelViewSet):
    queryset = EtapaEncomenda.objects.select_related("encomenda").all()
    serializer_class = EtapaEncomendaSerializer
    permission_classes = [IsAuthenticated, IsStaffLabOrReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_staff_lab(self.request.user):
            return qs
        if is_cliente(self.request.user):
            return qs.filter(encomenda__medico__clinica_id=get_perfil(self.request.user).clinica_id)
        return qs.none()


class EtapaTrabalhoViewSet(PgSafeModelViewSet):
    queryset = EtapaTrabalho.objects.select_related("trabalho", "colaborador").all()
    serializer_class = EtapaTrabalhoSerializer
    permission_classes = [IsAuthenticated, IsStaffLabOrReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_staff_lab(self.request.user):
            return qs
        if is_cliente(self.request.user):
            return qs.filter(trabalho__encomenda__medico__clinica_id=get_perfil(self.request.user).clinica_id)
        return qs.none()


class _TrabalhoAnexoViewSet(PgSafeModelViewSet):
    def get_permissions(self):
        if self.action in {"update", "partial_update", "destroy"}:
            return [IsAuthenticated(), IsStaffLab()]
        return [IsAuthenticated()]

    def perform_create(self, serializer):
        user = self.request.user
        if not (is_staff_lab(user) or is_cliente(user)):
            raise PermissionDenied("Sem permissão para adicionar anexos.")
        trabalho = serializer.validated_data["trabalho"]
        if is_cliente(user) and trabalho.encomenda.medico.clinica_id != get_perfil(user).clinica_id:
            raise PermissionDenied("Sem acesso a este trabalho.")
        with transaction.atomic():
            serializer.save()


class FicheiroViewSet(_TrabalhoAnexoViewSet):
    queryset = Ficheiro.objects.select_related("trabalho", "trabalho__encomenda__medico").all()
    serializer_class = FicheiroSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if is_staff_lab(self.request.user):
            return qs
        if is_cliente(self.request.user):
            return qs.filter(trabalho__encomenda__medico__clinica_id=get_perfil(self.request.user).clinica_id)
        return qs.none()

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        obj = self.get_object()
        return _safe_media_download(obj.caminho, filename=obj.nome)


class FotografiaViewSet(_TrabalhoAnexoViewSet):
    queryset = Fotografia.objects.select_related("trabalho", "trabalho__encomenda__medico").all()
    serializer_class = FotografiaSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if is_staff_lab(self.request.user):
            return qs
        if is_cliente(self.request.user):
            return qs.filter(trabalho__encomenda__medico__clinica_id=get_perfil(self.request.user).clinica_id)
        return qs.none()

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        obj = self.get_object()
        return _safe_media_download(obj.caminho)


class HistoricoAlteracaoViewSet(viewsets.ReadOnlyModelViewSet):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = HistoricoAlteracao.objects.select_related("encomenda", "encomenda__medico").all()
    serializer_class = HistoricoAlteracaoSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if is_staff_lab(self.request.user):
            return qs
        if is_cliente(self.request.user):
            return qs.filter(encomenda__medico__clinica_id=get_perfil(self.request.user).clinica_id)
        return qs.none()


# Notas internas e de clínica: utilizadores de clínica só veem notas marcadas com `visivel_cliente=True`.
class NotaTrabalhoViewSet(PgSafeModelViewSet):
    queryset = NotaTrabalho.objects.select_related("trabalho", "trabalho__encomenda__medico", "autor").all()
    serializer_class = NotaTrabalhoSerializer

    def get_permissions(self):
        if self.action in {"update", "partial_update", "destroy"}:
            return [IsAuthenticated(), IsStaffLab()]
        return [IsAuthenticated()]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_staff_lab(self.request.user):
            return qs
        if is_cliente(self.request.user):
            return qs.filter(
                trabalho__encomenda__medico__clinica_id=get_perfil(self.request.user).clinica_id,
                visivel_cliente=True,
            )
        return qs.none()

    def perform_create(self, serializer):
        user = self.request.user
        if not (is_staff_lab(user) or is_cliente(user)):
            raise PermissionDenied("Sem permissão para criar notas.")
        trabalho = serializer.validated_data["trabalho"]
        extra = {"autor": user}
        if is_cliente(user):
            if trabalho.encomenda.medico.clinica_id != get_perfil(user).clinica_id:
                raise PermissionDenied("Sem acesso a este trabalho.")
            extra["visivel_cliente"] = True
        with transaction.atomic():
            serializer.save(**extra)


class NotificacaoViewSet(PgSafeModelViewSet):
    queryset = Notificacao.objects.select_related("user", "trabalho").all()
    serializer_class = NotificacaoSerializer

    def get_permissions(self):
        if self.action in {"create", "update", "partial_update", "destroy"}:
            return [IsAuthenticated(), IsStaffLab()]
        return [IsAuthenticated()]

    def get_queryset(self):
        return super().get_queryset().filter(user=self.request.user)

    @action(detail=True, methods=["post"])
    def ler(self, request, pk=None):
        obj = self.get_object()
        obj.lida = True
        with transaction.atomic():
            obj.save(update_fields=["lida"])
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"], url_path="read")
    def read(self, request, pk=None):
        return self.ler(request, pk)


# Login clássico por username ou email: valida conta ativa, perfil configurado e devolve Token DRF.
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def login_view(request):
    username = str(request.data.get("username") or "").strip()
    email = str(request.data.get("email") or "").strip()
    password = str(request.data.get("password") or "")

    if not (username or email) or not password:
        return Response(
            {"detail": "Username ou email e palavra-passe são obrigatórios."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user_obj = None
    if username:
        user_obj = User.objects.filter(username=username).first()
    if user_obj is None and email:
        user_obj = User.objects.filter(email__iexact=email).first()

    auth_user = authenticate(username=user_obj.username, password=password) if user_obj else None
    if not auth_user or not auth_user.is_active:
        return Response({"detail": "Credenciais inválidas."}, status=status.HTTP_401_UNAUTHORIZED)
    if not auth_user.is_superuser and get_perfil(auth_user) is None:
        return Response({"detail": "Utilizador sem perfil configurado."}, status=status.HTTP_403_FORBIDDEN)

    token, _ = Token.objects.get_or_create(user=auth_user)
    return Response({"token": token.key, "user": AuthUserSerializer(auth_user).data})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    Token.objects.filter(user=request.user).delete()
    logout(request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def current_user_view(request):
    return Response(AuthUserSerializer(request.user).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsAdminLab])
def register_view(request):
    ser = RegistarUtilizadorSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    user = ser.save()
    return Response(AuthUserSerializer(user).data, status=status.HTTP_201_CREATED)


def _clinic_scope_or_403(user) -> int | None:
    if is_staff_lab(user):
        return None
    if is_cliente(user):
        return get_perfil(user).clinica_id
    raise PermissionDenied("Perfil sem acesso ao portal.")


# Agrega indicadores do painel usando queries ORM e vistas SQL (`vw_encomendas_atrasadas`, `vw_producao_por_clinica`), filtrando por clínica quando aplicável.
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard_view(request):
    clinica_id = _clinic_scope_or_403(request.user)
    enc_qs = Encomenda.objects.all()
    trab_qs = Trabalho.objects.all()

    if clinica_id is not None:
        enc_qs = enc_qs.filter(medico__clinica_id=clinica_id)
        trab_qs = trab_qs.filter(encomenda__medico__clinica_id=clinica_id)
        atrasadas = db_procedures.fetch_view(
            "vw_encomendas_atrasadas",
            "id_encomenda IN (SELECT e.id_encomenda FROM encomendas e JOIN medicos m ON e.id_medico = m.id_medico WHERE m.id_clinica = %s)",
            [clinica_id],
        )
        producao_clinicas = []
    else:
        atrasadas = db_procedures.fetch_view("vw_encomendas_atrasadas")
        producao_clinicas = db_procedures.fetch_view("vw_producao_por_clinica")

    return Response(
        {
            "total_encomendas": enc_qs.count(),
            "total_trabalhos": trab_qs.count(),
            "encomendas_atrasadas": len(atrasadas),
            "notificacoes_nao_lidas": Notificacao.objects.filter(user=request.user, lida=False).count(),
            "encomendas_por_estado": {
                estado: enc_qs.filter(estado=estado).count()
                for estado in enc_qs.values_list("estado", flat=True).distinct()
            },
            "trabalhos_por_estado": {
                estado: trab_qs.filter(estado=estado).count()
                for estado in trab_qs.values_list("estado", flat=True).distinct()
            },
            "producao_por_clinica": producao_clinicas,
        }
    )


# Helper partilhado que consulta vistas SQL da BD aplicando filtro de clínica para utilizadores CLIENTE.
def _encomenda_view_response(request, view_name: str):
    clinica_id = _clinic_scope_or_403(request.user)
    if clinica_id is not None:
        rows = db_procedures.fetch_view(
            view_name,
            "id_encomenda IN (SELECT e.id_encomenda FROM encomendas e JOIN medicos m ON e.id_medico = m.id_medico WHERE m.id_clinica = %s)",
            [clinica_id],
        )
    else:
        rows = db_procedures.fetch_view(view_name)
    return Response(rows)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def vista_encomendas_detalhe(request):
    return _encomenda_view_response(request, "vw_encomendas_detalhe")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def vista_trabalhos_producao(request):
    return _encomenda_view_response(request, "vw_trabalhos_producao")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def vista_encomendas_atrasadas(request):
    return _encomenda_view_response(request, "vw_encomendas_atrasadas")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def vista_encomendas_resumo(request):
    return _encomenda_view_response(request, "vw_encomendas_resumo")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def vista_materiais_por_trabalho(request):
    clinica_id = _clinic_scope_or_403(request.user)
    clauses: list[str] = []
    params: list[int] = []

    if clinica_id is not None:
        clauses.append(
            "id_trabalho IN (SELECT t.id_trabalho FROM trabalhos t "
            "JOIN encomendas e ON t.id_encomenda = e.id_encomenda "
            "JOIN medicos m ON e.id_medico = m.id_medico WHERE m.id_clinica = %s)"
        )
        params.append(clinica_id)

    raw_id_trabalho = request.query_params.get("id_trabalho")
    if raw_id_trabalho is not None:
        try:
            id_trabalho = int(raw_id_trabalho)
        except ValueError:
            return Response({"id_trabalho": ["Tem de ser um número inteiro."]}, status=400)
        clauses.append("id_trabalho = %s")
        params.append(id_trabalho)

    where_sql = " AND ".join(clauses)
    return Response(db_procedures.fetch_view("vw_materiais_por_trabalho", where_sql, params))


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsStaffLab])
def vista_producao_por_clinica(request):
    return Response(db_procedures.fetch_view("vw_producao_por_clinica"))
