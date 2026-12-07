from datetime import timedelta
import hashlib
import json
import secrets
import uuid

from django.contrib.auth import authenticate, logout
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .models import (
    Clinic,
    Doctor,
    Employee,
    Group,
    Material,
    Message,
    NewsletterSubscription,
    Note,
    Notification,
    PasswordResetCode,
    Request,
    Stage,
    StlFile,
    Work,
    WorkRequest,
    WorkType,
)
from .lab.permissions import (
    IsLabOrReadOnly,
    IsLabUser,
    get_profile,
    is_clinic_user,
    is_lab_user,
    recipient_ids_for_user,
    resolve_actor_id,
)
from .serializers import (
    ClinicSerializer,
    ContactInquirySerializer,
    DoctorSerializer,
    EmployeeSerializer,
    GroupSerializer,
    MaterialSerializer,
    MessageSerializer,
    NewsletterSubscriptionSerializer,
    NoteSerializer,
    NotificationSerializer,
    RequestSerializer,
    StageSerializer,
    StlFileSerializer,
    UserSerializer,
    WorkRequestSerializer,
    WorkSerializer,
    WorkTypeSerializer,
)


def _notify(recipient_id, title, message, work=None, work_request=None):
    if not recipient_id:
        return None
    return Notification.objects.create(
        id=str(uuid.uuid4()),
        recipient_id=str(recipient_id),
        title=title,
        message=message,
        work=work,
        work_request=work_request,
    )


def _notify_lab(title, message, work=None, work_request=None):
    sent = set()
    for emp in Employee.objects.filter(notifications_enabled=True):
        if emp.id not in sent:
            _notify(emp.id, title, message, work=work, work_request=work_request)
            sent.add(emp.id)
    for lab_user in User.objects.filter(profile__role__in=["admin", "tecnico"], is_active=True):
        actor_id = resolve_actor_id(lab_user)
        if actor_id not in sent:
            _notify(actor_id, title, message, work=work, work_request=work_request)
            sent.add(actor_id)


def _messages_for_user(user):
    profile = get_profile(user)
    if is_lab_user(user):
        return Message.objects.all()
    if is_clinic_user(user):
        clinic_id = profile.clinic_id
        other_clinic_ids = Clinic.objects.exclude(id=clinic_id).values_list("id", flat=True)
        return Message.objects.filter(
            Q(work__work_request__clinic_id=clinic_id)
            | Q(author_id=clinic_id)
            | (Q(work__isnull=True) & ~Q(author_id__in=other_clinic_ids))
        )
    return Message.objects.none()


class IdViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    authentication_classes = [TokenAuthentication]

    def create(self, request, *args, **kwargs):
        data = request.data.copy()
        data.setdefault("id", str(uuid.uuid4()))
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response(serializer.data, status=status.HTTP_201_CREATED, headers=self.get_success_headers(serializer.data))

    def perform_create(self, serializer):
        serializer.save()


class ClinicViewSet(IdViewSet):
    queryset = Clinic.objects.all()
    serializer_class = ClinicSerializer
    permission_classes = [IsAuthenticated, IsLabOrReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_clinic_user(self.request.user):
            return qs.filter(id=get_profile(self.request.user).clinic_id)
        if is_lab_user(self.request.user):
            return qs
        return qs.none()


class DoctorViewSet(IdViewSet):
    queryset = Doctor.objects.select_related("clinic").all()
    serializer_class = DoctorSerializer
    permission_classes = [IsAuthenticated, IsLabOrReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_clinic_user(self.request.user):
            return qs.filter(clinic_id=get_profile(self.request.user).clinic_id)
        if is_lab_user(self.request.user):
            return qs
        return qs.none()


class EmployeeViewSet(IdViewSet):
    queryset = Employee.objects.all()
    serializer_class = EmployeeSerializer
    permission_classes = [IsAuthenticated, IsLabUser]


class GroupViewSet(IdViewSet):
    queryset = Group.objects.all()
    serializer_class = GroupSerializer
    permission_classes = [IsAuthenticated, IsLabOrReadOnly]


class StageViewSet(IdViewSet):
    queryset = Stage.objects.all()
    serializer_class = StageSerializer
    permission_classes = [IsAuthenticated, IsLabUser]


class WorkTypeViewSet(IdViewSet):
    queryset = WorkType.objects.all()
    serializer_class = WorkTypeSerializer
    permission_classes = [IsAuthenticated, IsLabOrReadOnly]


class WorkRequestViewSet(IdViewSet):
    queryset = WorkRequest.objects.select_related("clinic", "doctor").all()
    serializer_class = WorkRequestSerializer

    def get_permissions(self):
        if self.action in {"update", "partial_update", "destroy", "accept", "reject"}:
            return [IsAuthenticated(), IsLabUser()]
        return [IsAuthenticated()]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_clinic_user(self.request.user):
            return qs.filter(clinic_id=get_profile(self.request.user).clinic_id)
        if is_lab_user(self.request.user):
            return qs
        return qs.none()

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        if not (is_clinic_user(request.user) or is_lab_user(request.user)):
            raise PermissionDenied("Sem permissão para criar pedidos.")

        payload = request.data.copy()
        items = payload.pop("itens", [])
        if isinstance(items, str):
            try:
                items = json.loads(items)
            except json.JSONDecodeError:
                return Response({"itens": ["Formato inválido."]}, status=status.HTTP_400_BAD_REQUEST)
        notas = str(payload.pop("notas", "") or "").strip()
        top_material = str(payload.pop("material", "") or "").strip()

        profile = get_profile(request.user)
        if is_clinic_user(request.user):
            payload["clinicaId"] = profile.clinic_id
            payload["estado"] = "em_avaliacao"
            if not Doctor.objects.filter(id=payload.get("medicoId"), clinic_id=profile.clinic_id).exists():
                return Response({"medicoId": ["O médico selecionado não pertence a esta clínica."]}, status=status.HTTP_400_BAD_REQUEST)
        else:
            payload.setdefault("estado", "aceite")

        payload.setdefault("id", str(uuid.uuid4()))
        if not payload.get("referencia"):
            year = timezone.now().year
            seq = WorkRequest.objects.count() + 1
            ref = f"PED-{year}-{seq:04d}"
            while WorkRequest.objects.filter(reference=ref).exists():
                seq += 1
                ref = f"PED-{year}-{seq:04d}"
            payload["referencia"] = ref

        serializer = self.get_serializer(data=payload)
        serializer.is_valid(raise_exception=True)
        work_request = serializer.save()

        actor_id = resolve_actor_id(request.user)
        if is_lab_user(request.user) and work_request.status == "aceite":
            work_request.accepted_at = timezone.now()
            work_request.accepted_by = actor_id
            work_request.save(update_fields=["accepted_at", "accepted_by"])

        created_works = []
        for idx, item in enumerate(items or []):
            if not isinstance(item, dict):
                raise serializers.ValidationError({"itens": ["Cada item deve ser um objeto."]})
            tipo_id = item.get("tipoId")
            teeth = item.get("dentes", [])
            work_type = WorkType.objects.filter(id=tipo_id).first()
            if not work_type or not isinstance(teeth, list):
                raise serializers.ValidationError({"itens": ["tipoId e dentes são obrigatórios e válidos."]})
            raw_mat = item.get("material") if isinstance(item.get("material"), str) else top_material
            work = Work.objects.create(
                id=str(uuid.uuid4()),
                work_request=work_request,
                reference=f"{work_request.reference}-{chr(65 + idx)}",
                work_type=work_type,
                status="em_avaliacao" if work_request.status == "em_avaliacao" else "por_iniciar",
                current_stage_id=(work_type.stage_ids or [""])[0],
                teeth=teeth,
                material=(raw_mat or "").strip(),
            )
            created_works.append(work)

        if notas and created_works:
            Note.objects.create(
                id=str(uuid.uuid4()),
                work=created_works[0],
                author_id=actor_id,
                content=notas,
                visible_to_clinic=True,
            )

        if is_clinic_user(request.user):
            _notify_lab(
                "Novo pedido",
                f"{work_request.reference} recebido.",
                work_request=work_request,
            )

        data = self.get_serializer(work_request).data
        data["trabalhos"] = WorkSerializer(created_works, many=True, context={"request": request}).data
        return Response(data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        obj = self.get_object()
        obj.status = "aceite"
        obj.accepted_at = timezone.now()
        obj.accepted_by = resolve_actor_id(request.user)
        obj.save(update_fields=["status", "accepted_at", "accepted_by"])
        obj.works.filter(status="em_avaliacao").update(status="por_iniciar")
        _notify(
            obj.clinic_id,
            "Pedido aceite",
            f"{obj.reference} foi aceite pelo laboratório.",
            work_request=obj,
        )
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        obj = self.get_object()
        obj.status = "recusado"
        obj.save(update_fields=["status"])
        obj.works.update(status="recusado")
        _notify(
            obj.clinic_id,
            "Pedido recusado",
            f"{obj.reference} foi recusado.",
            work_request=obj,
        )
        return Response(self.get_serializer(obj).data)


class WorkViewSet(IdViewSet):
    queryset = Work.objects.select_related("work_request", "work_type").all()
    serializer_class = WorkSerializer

    def get_permissions(self):
        if self.action in {"list", "retrieve"}:
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsLabUser()]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_clinic_user(self.request.user):
            return qs.filter(work_request__clinic_id=get_profile(self.request.user).clinic_id)
        if is_lab_user(self.request.user):
            return qs
        return qs.none()

    @action(detail=True, methods=["post"])
    def advance(self, request, pk=None):
        obj = self.get_object()
        if obj.status in {"entregue", "cancelado", "recusado"}:
            return Response({"detail": "Este trabalho já não pode avançar de etapa."}, status=400)
        if not obj.current_stage_id and not request.data.get("proximaEtapaId"):
            return Response({"detail": "O trabalho não tem etapa atual."}, status=400)

        now = timezone.now()
        now_iso = now.isoformat()
        actor_id = resolve_actor_id(request.user)
        records = list(obj.stage_records or [])

        if obj.current_stage_id:
            current_rec = next(
                (r for r in records if r.get("etapaId") == obj.current_stage_id and not r.get("concluidoEm")),
                None,
            )
            if current_rec is not None:
                current_rec["concluidoEm"] = now_iso
                current_rec["concluidoPorId"] = actor_id
            else:
                records.append({
                    "etapaId": obj.current_stage_id,
                    "iniciadoEm": now_iso,
                    "concluidoEm": now_iso,
                    "colaboradorId": obj.assigned_to or actor_id,
                    "concluidoPorId": actor_id,
                })

        requested_next = request.data.get("proximaEtapaId")
        if requested_next:
            next_stage_id = str(requested_next).strip()
        else:
            stage_ids = list(obj.work_type.stage_ids or [])
            if obj.current_stage_id in stage_ids:
                idx = stage_ids.index(obj.current_stage_id)
                next_stage_id = stage_ids[idx + 1] if idx + 1 < len(stage_ids) else "concluido"
            else:
                next_stage_id = "concluido"

        if next_stage_id == "concluido":
            obj.status = "concluido"
            obj.completed_at = now
            obj.stage_records = records
            obj.save(update_fields=["status", "completed_at", "stage_records", "updated_at"])
            _notify(
                obj.work_request.clinic_id,
                "Trabalho concluído",
                f"{obj.reference} foi concluído pelo laboratório.",
                work=obj,
            )
            return Response(self.get_serializer(obj).data)

        stage = Stage.objects.filter(id=next_stage_id).first()
        if not stage:
            return Response({"proximaEtapaId": ["Etapa seguinte inválida."]}, status=400)

        obj.current_stage_id = stage.id
        if "atribuidoA" in request.data:
            raw_assigned = request.data.get("atribuidoA")
            obj.assigned_to = str(raw_assigned).strip() if raw_assigned else None

        records.append({
            "etapaId": stage.id,
            "iniciadoEm": now_iso,
            "concluidoEm": None,
            "colaboradorId": obj.assigned_to or actor_id,
            "concluidoPorId": None,
        })
        obj.stage_records = records
        if "prova" in stage.name.lower():
            obj.status = "em_prova"
            _notify(
                obj.work_request.clinic_id,
                "Trabalho em prova",
                f"{obj.reference} seguiu para prova clínica.",
                work=obj,
            )
        else:
            obj.status = "em_processamento"

        obj.save(update_fields=["current_stage_id", "assigned_to", "stage_records", "status", "updated_at"])
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        obj = self.get_object()
        raw_col = request.data.get("colaboradorId") if "colaboradorId" in request.data else request.data.get("atribuidoA")
        col_id = str(raw_col).strip() if raw_col else None
        obj.assigned_to = col_id or None
        if obj.assigned_to and obj.status == "por_iniciar":
            obj.status = "em_processamento"
        obj.save(update_fields=["assigned_to", "status", "updated_at"])
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def hold(self, request, pk=None):
        obj = self.get_object()
        motivo = str(request.data.get("motivo", "")).strip()
        if not motivo:
            return Response({"motivo": ["Indique o motivo da suspensão."]}, status=400)
        waits = list(obj.waits or [])
        obj.status_before_waiting = obj.status
        obj.status = "em_espera"
        obj.waiting_reason = motivo
        waits.append({
            "iniciadoEm": timezone.now().isoformat(),
            "motivo": motivo,
            "colaboradorId": resolve_actor_id(request.user),
            "concluidoEm": None,
        })
        obj.waits = waits
        obj.save(update_fields=["status_before_waiting", "status", "waiting_reason", "waits", "updated_at"])
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def resume(self, request, pk=None):
        obj = self.get_object()
        now_iso = timezone.now().isoformat()
        waits = list(obj.waits or [])
        for wait_item in waits:
            if not wait_item.get("concluidoEm"):
                wait_item["concluidoEm"] = now_iso
        obj.status = obj.status_before_waiting or "em_processamento"
        obj.waiting_reason = None
        obj.waits = waits
        obj.save(update_fields=["status", "waiting_reason", "waits", "updated_at"])
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def deliver(self, request, pk=None):
        obj = self.get_object()
        obj.status = "entregue"
        obj.completed_at = timezone.now()
        obj.save(update_fields=["status", "completed_at", "updated_at"])
        _notify(
            obj.work_request.clinic_id,
            "Trabalho entregue",
            f"{obj.reference} foi marcado como entregue.",
            work=obj,
        )
        return Response(self.get_serializer(obj).data)


class MaterialViewSet(IdViewSet):
    queryset = Material.objects.all()
    serializer_class = MaterialSerializer
    permission_classes = [IsAuthenticated, IsLabUser]


class RequestViewSet(IdViewSet):
    queryset = Request.objects.select_related("work", "work__work_request", "doctor").all()
    serializer_class = RequestSerializer

    def get_permissions(self):
        if self.action in {"decide", "update", "partial_update", "destroy"}:
            return [IsAuthenticated(), IsLabUser()]
        return [IsAuthenticated()]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_clinic_user(self.request.user):
            return qs.filter(work__work_request__clinic_id=get_profile(self.request.user).clinic_id)
        if is_lab_user(self.request.user):
            return qs
        return qs.none()

    def create(self, request, *args, **kwargs):
        work_id = request.data.get("trabalhoId")
        work = Work.objects.select_related("work_request", "work_request__doctor").filter(id=work_id).first()
        if not work:
            return Response({"trabalhoId": ["Trabalho inválido."]}, status=400)
        if is_clinic_user(request.user) and work.work_request.clinic_id != get_profile(request.user).clinic_id:
            raise PermissionDenied("Sem acesso a este trabalho.")

        tipo = str(request.data.get("tipo", "")).strip()
        if tipo in {"reabertura", "conserto"} and work.status != "entregue":
            return Response(
                {"detail": "Reabertura e conserto só podem ser solicitados para trabalhos Entregues."},
                status=400,
            )

        profile = get_profile(request.user)
        req_doc = str(request.data.get("medicoId") or "").strip()
        doctor = Doctor.objects.filter(id=req_doc, clinic_id=work.work_request.clinic_id).first() if req_doc else None
        if not doctor and profile and profile.doctor_id:
            doctor = Doctor.objects.filter(id=profile.doctor_id, clinic_id=work.work_request.clinic_id).first()
        if not doctor:
            doctor = work.work_request.doctor

        data = request.data.copy()
        data.setdefault("id", str(uuid.uuid4()))
        data["estado"] = "pendente"
        data["medicoId"] = doctor.id
        data.setdefault("termoAceiteEm", timezone.now().isoformat())
        data.setdefault("termoVersao", "2026.1")

        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()

        _notify_lab(
            f"Nova solicitação de {tipo}",
            f"{work.reference}: {instance.reason}",
            work=work,
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED, headers=self.get_success_headers(serializer.data))

    @transaction.atomic
    @action(detail=True, methods=["post"])
    def decide(self, request, pk=None):
        obj = self.get_object()
        if obj.status != "pendente":
            return Response({"detail": "Esta solicitação já foi decidida."}, status=400)
        decision = request.data.get("aceite")
        if not isinstance(decision, bool):
            return Response({"aceite": ["Este campo deve ser booleano."]}, status=400)

        obj.status = "aceite" if decision else "recusada"
        obj.decided_by = resolve_actor_id(request.user)
        obj.save(update_fields=["status", "decided_by"])

        if decision:
            work = obj.work
            if obj.type == "cancelamento":
                work.status = "cancelado"
                work.save(update_fields=["status", "updated_at"])
            else:
                first_stage = (work.work_type.stage_ids or [""])[0]
                work.status = "por_iniciar"
                work.current_stage_id = first_stage
                work.stage_records = []
                work.assigned_to = None
                work.completed_at = None
                work.save(update_fields=["status", "current_stage_id", "stage_records", "assigned_to", "completed_at", "updated_at"])

        _notify(
            obj.work.work_request.clinic_id,
            f"Solicitação {obj.status}",
            f"A solicitação de {obj.type} para {obj.work.reference} foi {obj.status}.",
            work=obj.work,
        )
        return Response(self.get_serializer(obj).data)


class NotificationViewSet(IdViewSet):
    queryset = Notification.objects.all()
    serializer_class = NotificationSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        return qs.filter(recipient_id__in=recipient_ids_for_user(self.request.user))

    @action(detail=True, methods=["post"])
    def mark_read(self, request, pk=None):
        obj = self.get_object()
        obj.read = True
        obj.save(update_fields=["read"])
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"], url_path="read")
    def read(self, request, pk=None):
        return self.mark_read(request, pk)


class NoteViewSet(IdViewSet):
    queryset = Note.objects.select_related("work", "work__work_request").all()
    serializer_class = NoteSerializer

    def get_permissions(self):
        if self.action in {"update", "partial_update", "destroy"}:
            return [IsAuthenticated(), IsLabUser()]
        return [IsAuthenticated()]

    def get_queryset(self):
        qs = super().get_queryset()
        if is_clinic_user(self.request.user):
            return qs.filter(work__work_request__clinic_id=get_profile(self.request.user).clinic_id, visible_to_clinic=True)
        if is_lab_user(self.request.user):
            return qs
        return qs.none()

    def create(self, request, *args, **kwargs):
        work = Work.objects.select_related("work_request").filter(id=request.data.get("trabalhoId")).first()
        if not work:
            return Response({"trabalhoId": ["Trabalho inválido."]}, status=400)
        if is_clinic_user(request.user) and work.work_request.clinic_id != get_profile(request.user).clinic_id:
            raise PermissionDenied("Sem acesso a este trabalho.")

        data = request.data.copy()
        data.setdefault("id", str(uuid.uuid4()))
        data["autorId"] = resolve_actor_id(request.user)
        if is_clinic_user(request.user):
            data["visivelClinica"] = True

        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response(serializer.data, status=status.HTTP_201_CREATED, headers=self.get_success_headers(serializer.data))


class MessageViewSet(IdViewSet):
    queryset = Message.objects.select_related("work", "work__work_request").all()
    serializer_class = MessageSerializer

    def get_permissions(self):
        if self.action in {"update", "partial_update", "destroy"}:
            return [IsAuthenticated(), IsLabUser()]
        return [IsAuthenticated()]

    def get_queryset(self):
        return _messages_for_user(self.request.user)

    def perform_create(self, serializer):
        profile = get_profile(self.request.user)
        work_id = serializer.validated_data.get("work_id")
        if work_id:
            work = Work.objects.select_related("work_request").filter(id=work_id).first()
            if not work:
                raise serializers.ValidationError({"trabalhoId": ["Trabalho inválido."]})
            if is_clinic_user(self.request.user) and work.work_request.clinic_id != profile.clinic_id:
                raise PermissionDenied("Sem acesso a este trabalho.")
        serializer.save(
            id=str(uuid.uuid4()),
            author_id=resolve_actor_id(self.request.user),
            author_name=profile.display_name,
        )


class StlFileViewSet(IdViewSet):
    queryset = StlFile.objects.select_related("work", "work__work_request").all()
    serializer_class = StlFileSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if is_clinic_user(self.request.user):
            return qs.filter(work__work_request__clinic_id=get_profile(self.request.user).clinic_id)
        if is_lab_user(self.request.user):
            return qs
        return qs.none()

    def create(self, request, *args, **kwargs):
        work = Work.objects.select_related("work_request").filter(id=request.data.get("trabalhoId")).first()
        if not work:
            return Response({"trabalhoId": ["Trabalho inválido."]}, status=400)
        if is_clinic_user(request.user) and work.work_request.clinic_id != get_profile(request.user).clinic_id:
            raise PermissionDenied("Sem acesso a este trabalho.")
        return super().create(request, *args, **kwargs)

    @action(detail=True, methods=["get"], url_path="download")
    def download(self, request, pk=None):
        obj = self.get_object()
        if not obj.file:
            return Response({"detail": "Ficheiro não encontrado."}, status=404)
        return FileResponse(obj.file.open("rb"), as_attachment=True, filename=obj.name)


@api_view(["POST"])
@permission_classes([AllowAny])
def login_view(request):
    email = str(request.data.get("email", "")).strip().lower()
    password = request.data.get("password", "")
    if not email or not password:
        return Response({"detail": "Email e palavra-passe são obrigatórios."}, status=400)
    user = User.objects.filter(email__iexact=email).first()
    user = authenticate(username=user.username, password=password) if user else None
    if not user or not user.is_active or not hasattr(user, "profile"):
        return Response({"detail": "Email ou palavra-passe incorretos."}, status=401)
    token, _ = Token.objects.get_or_create(user=user)
    return Response({"token": token.key, "user": UserSerializer(user).data})


@api_view(["POST"])
@permission_classes([AllowAny])
def omd_login_view(request):
    number = "".join(c for c in str(request.data.get("omd", "")) if c.isdigit())
    pin = str(request.data.get("pin", ""))
    doctor = next((d for d in Doctor.objects.filter(active=True) if "".join(c for c in d.order_number if c.isdigit()) == number and d.pin == pin), None)
    if not doctor:
        return Response({"detail": "Cédula OMD ou PIN incorretos."}, status=401)
    user = User.objects.filter(profile__clinic_id=doctor.clinic_id, profile__role="clinica").first()
    if not user:
        return Response({"detail": "A clínica deste médico não tem utilizador configurado."}, status=401)
    user.profile.doctor_id = doctor.id
    user.profile.save(update_fields=["doctor_id"])
    token, _ = Token.objects.get_or_create(user=user)
    return Response({"token": token.key, "user": UserSerializer(user).data})


@api_view(["POST"])
def logout_view(request):
    Token.objects.filter(user=request.user).delete()
    logout(request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
def current_user_view(request):
    return Response(UserSerializer(request.user).data)


@api_view(["GET"])
def bootstrap_view(request):
    ctx = {"request": request}
    notif_qs = Notification.objects.filter(recipient_id__in=recipient_ids_for_user(request.user))

    if is_clinic_user(request.user):
        clinic_id = get_profile(request.user).clinic_id
        payload = {
            "clinicas": ClinicSerializer(Clinic.objects.filter(id=clinic_id), many=True, context=ctx).data,
            "medicos": DoctorSerializer(Doctor.objects.filter(clinic_id=clinic_id), many=True, context=ctx).data,
            "colaboradores": [],
            "grupos": GroupSerializer(Group.objects.filter(active=True), many=True, context=ctx).data,
            "etapas": [],
            "tipos": WorkTypeSerializer(WorkType.objects.filter(active=True), many=True, context=ctx).data,
            "pedidosTrabalho": WorkRequestSerializer(WorkRequest.objects.filter(clinic_id=clinic_id), many=True, context=ctx).data,
            "trabalhos": WorkSerializer(Work.objects.filter(work_request__clinic_id=clinic_id), many=True, context=ctx).data,
            "materiais": [],
            "solicitacoes": RequestSerializer(Request.objects.filter(work__work_request__clinic_id=clinic_id), many=True, context=ctx).data,
            "notificacoes": NotificationSerializer(notif_qs, many=True, context=ctx).data,
            "notas": NoteSerializer(Note.objects.filter(work__work_request__clinic_id=clinic_id, visible_to_clinic=True), many=True, context=ctx).data,
            "mensagens": MessageSerializer(_messages_for_user(request.user), many=True, context=ctx).data,
            "ficheiros": StlFileSerializer(StlFile.objects.filter(work__work_request__clinic_id=clinic_id), many=True, context=ctx).data,
        }
        return Response(payload)

    if is_lab_user(request.user):
        return Response({
            "clinicas": ClinicSerializer(Clinic.objects.all(), many=True, context=ctx).data,
            "medicos": DoctorSerializer(Doctor.objects.all(), many=True, context=ctx).data,
            "colaboradores": EmployeeSerializer(Employee.objects.all(), many=True, context=ctx).data,
            "grupos": GroupSerializer(Group.objects.all(), many=True, context=ctx).data,
            "etapas": StageSerializer(Stage.objects.all(), many=True, context=ctx).data,
            "tipos": WorkTypeSerializer(WorkType.objects.all(), many=True, context=ctx).data,
            "pedidosTrabalho": WorkRequestSerializer(WorkRequest.objects.all(), many=True, context=ctx).data,
            "trabalhos": WorkSerializer(Work.objects.all(), many=True, context=ctx).data,
            "materiais": MaterialSerializer(Material.objects.all(), many=True, context=ctx).data,
            "solicitacoes": RequestSerializer(Request.objects.all(), many=True, context=ctx).data,
            "notificacoes": NotificationSerializer(notif_qs, many=True, context=ctx).data,
            "notas": NoteSerializer(Note.objects.all(), many=True, context=ctx).data,
            "mensagens": MessageSerializer(Message.objects.all(), many=True, context=ctx).data,
            "ficheiros": StlFileSerializer(StlFile.objects.all(), many=True, context=ctx).data,
        })

    raise PermissionDenied("Perfil de utilizador sem acesso ao portal.")


@api_view(["GET"])
def dashboard_view(request):
    work_qs = Work.objects.all()
    request_qs = WorkRequest.objects.all()
    if is_clinic_user(request.user):
        clinic_id = get_profile(request.user).clinic_id
        work_qs = work_qs.filter(work_request__clinic_id=clinic_id)
        request_qs = request_qs.filter(clinic_id=clinic_id)
    elif not is_lab_user(request.user):
        work_qs = work_qs.none()
        request_qs = request_qs.none()

    return Response({
        "trabalhosTotal": work_qs.count(),
        "pedidosPendentes": request_qs.filter(status="em_avaliacao").count(),
        "trabalhosPorEstado": {
            status_name: work_qs.filter(status=status_name).count()
            for status_name in work_qs.values_list("status", flat=True).distinct()
        },
        "notificacoesNaoLidas": Notification.objects.filter(
            read=False,
            recipient_id__in=recipient_ids_for_user(request.user),
        ).count(),
    })


@api_view(["POST"])
@permission_classes([AllowAny])
def public_contact_view(request):
    data = request.data.copy()
    data["id"] = str(uuid.uuid4())
    serializer = ContactInquirySerializer(data=data)
    serializer.is_valid(raise_exception=True)
    inquiry = serializer.save()
    send_mail(
        subject=f"[LAB CD] Contacto: {inquiry.subject}",
        message=f"Nome: {inquiry.name}\nEmail: {inquiry.email}\n\n{inquiry.message}",
        from_email=None,
        recipient_list=["geral@laboratoriocatarinadomingos.pt"],
        fail_silently=True,
    )
    return Response(
        {
            "detail": "Pedido registado. A equipa do laboratório responde por email em dia útil.",
            "id": inquiry.id,
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def public_newsletter_view(request):
    data = request.data.copy()
    raw_email = str(data.get("email", "")).strip().lower()
    data["email"] = raw_email
    data["id"] = str(uuid.uuid4())
    serializer = NewsletterSubscriptionSerializer(data=data)
    serializer.is_valid(raise_exception=True)
    existing = NewsletterSubscription.objects.filter(email__iexact=raw_email).first()
    if existing:
        existing.email = raw_email
        existing.consent = True
        existing.save(update_fields=["email", "consent"])
    else:
        serializer.save()
    return Response(
        {"detail": "Subscrição registada com sucesso."},
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def password_reset_request_view(request):
    email = str(request.data.get("email", "")).strip().lower()
    if not email or "@" not in email:
        return Response({"email": ["Introduza um email válido."]}, status=400)

    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if user:
        PasswordResetCode.objects.filter(user=user, used=False).update(used=True)
        code = secrets.token_hex(3).upper()
        PasswordResetCode.objects.create(
            id=str(uuid.uuid4()),
            user=user,
            code_hash=hashlib.sha256(code.encode("utf-8")).hexdigest(),
            expires_at=timezone.now() + timedelta(minutes=15),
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
        status=200,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def password_reset_confirm_view(request):
    email = str(request.data.get("email", "")).strip().lower()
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
        PasswordResetCode.objects.filter(
            user=user,
            code_hash=code_hash,
            used=False,
            expires_at__gte=timezone.now(),
        )
        .order_by("-created_at")
        .first()
    )
    if not reset_obj:
        return Response({"detail": "Código inválido ou expirado."}, status=400)

    user.set_password(password)
    user.save(update_fields=["password"])
    reset_obj.used = True
    reset_obj.save(update_fields=["used"])
    Token.objects.filter(user=user).delete()

    return Response({"detail": "Palavra-passe alterada com sucesso."}, status=200)
