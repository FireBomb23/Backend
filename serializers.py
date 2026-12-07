from django.contrib.auth.models import User
from rest_framework import serializers
from .models import (
    Clinic, Doctor, Employee, Group, Stage, WorkType, WorkRequest, Work,
    Material, Request, Notification, Note, Message, StlFile, UserProfile,
    ContactInquiry, NewsletterSubscription,
)
from .lab.permissions import is_clinic_user, resolve_actor_id


class UserSerializer(serializers.ModelSerializer):
    utilizadorId = serializers.SerializerMethodField()
    papel = serializers.CharField(source="profile.role", read_only=True)
    nome = serializers.CharField(source="profile.display_name", read_only=True)
    medicoId = serializers.CharField(source="profile.doctor_id", read_only=True, allow_null=True)

    class Meta:
        model = User
        fields = ("id", "username", "email", "utilizadorId", "papel", "nome", "medicoId")

    def get_utilizadorId(self, obj):
        return resolve_actor_id(obj)


class ClinicSerializer(serializers.ModelSerializer):
    nome = serializers.CharField(source="name")
    morada = serializers.CharField(source="address")
    faturacao = serializers.CharField(source="billing")
    ativa = serializers.BooleanField(source="active")
    validada = serializers.BooleanField(source="validated")
    notificacoesAtivas = serializers.BooleanField(source="notifications_enabled", required=False)
    class Meta:
        model = Clinic
        fields = ("id", "nome", "email", "morada", "nif", "faturacao", "ativa", "validada", "notificacoesAtivas")


class DoctorSerializer(serializers.ModelSerializer):
    nome = serializers.CharField(source="name")
    clinicaId = serializers.CharField(source="clinic_id")
    numeroOrdem = serializers.CharField(source="order_number")
    ativo = serializers.BooleanField(source="active")
    especialidade = serializers.CharField(source="specialty")
    telefone = serializers.CharField(source="phone")
    class Meta:
        model = Doctor
        fields = ("id", "clinicaId", "nome", "numeroOrdem", "ativo", "pin", "especialidade", "email", "telefone")
        extra_kwargs = {"pin": {"write_only": True}}


class EmployeeSerializer(serializers.ModelSerializer):
    nome = serializers.CharField(source="name")
    funcao = serializers.CharField(source="role")
    permissoes = serializers.ListField(source="permissions", child=serializers.CharField())
    notificacoesAtivas = serializers.BooleanField(source="notifications_enabled", required=False)
    class Meta:
        model = Employee
        fields = ("id", "nome", "email", "funcao", "permissoes", "notificacoesAtivas")


class GroupSerializer(serializers.ModelSerializer):
    nome = serializers.CharField(source="name")
    ordem = serializers.IntegerField(source="order")
    ativo = serializers.BooleanField(source="active")
    class Meta:
        model = Group
        fields = ("id", "nome", "ordem", "ativo")


class StageSerializer(serializers.ModelSerializer):
    nome = serializers.CharField(source="name")
    cor = serializers.CharField(source="color")
    ordem = serializers.IntegerField(source="order")
    ativa = serializers.BooleanField(source="active")
    class Meta:
        model = Stage
        fields = ("id", "nome", "cor", "ordem", "ativa")


class WorkTypeSerializer(serializers.ModelSerializer):
    nome = serializers.CharField(source="name")
    grupoId = serializers.CharField(source="group_id")
    descricao = serializers.CharField(source="description")
    etapaIds = serializers.ListField(source="stage_ids", child=serializers.CharField())
    ativo = serializers.BooleanField(source="active")
    class Meta:
        model = WorkType
        fields = ("id", "grupoId", "nome", "descricao", "etapaIds", "ativo")


class WorkRequestSerializer(serializers.ModelSerializer):
    referencia = serializers.CharField(source="reference")
    clinicaId = serializers.CharField(source="clinic_id")
    medicoId = serializers.CharField(source="doctor_id")
    paciente = serializers.CharField(source="patient")
    estado = serializers.CharField(source="status")
    prazo = serializers.DateTimeField(source="deadline")
    proximaConsulta = serializers.DateTimeField(source="next_appointment", allow_null=True, required=False)
    criadoEm = serializers.DateTimeField(source="created_at", read_only=True)
    aceiteEm = serializers.DateTimeField(source="accepted_at", allow_null=True, read_only=True)
    aceitePor = serializers.CharField(source="accepted_by", allow_null=True, read_only=True)
    class Meta:
        model = WorkRequest
        fields = ("id", "referencia", "clinicaId", "medicoId", "paciente", "estado", "prazo", "proximaConsulta", "criadoEm", "aceiteEm", "aceitePor")
    def validate_paciente(self, value):
        if not value.strip():
            raise serializers.ValidationError("O paciente é obrigatório.")
        return value


class WorkSerializer(serializers.ModelSerializer):
    pedidoTrabalhoId = serializers.CharField(source="work_request_id")
    etapaAtualId = serializers.CharField(source="current_stage_id")
    etapas = serializers.JSONField(source="stage_records")
    dentes = serializers.ListField(source="teeth", child=serializers.CharField())
    materialClinica = serializers.BooleanField(source="clinic_material", required=False)
    materialIds = serializers.ListField(source="material_ids", child=serializers.CharField(), required=False)
    material = serializers.CharField(required=False, allow_blank=True)
    atribuidoA = serializers.CharField(source="assigned_to", allow_null=True, required=False)
    motivoEspera = serializers.CharField(source="waiting_reason", allow_null=True, required=False)
    estadoAntesEspera = serializers.CharField(source="status_before_waiting", allow_null=True, required=False)
    esperas = serializers.JSONField(source="waits", required=False)
    criadoEm = serializers.DateTimeField(source="created_at", read_only=True)
    atualizadoEm = serializers.DateTimeField(source="updated_at", read_only=True)
    concluidoEm = serializers.DateTimeField(source="completed_at", allow_null=True, read_only=True)
    tipoId = serializers.CharField(source="work_type_id")
    referencia = serializers.CharField(source="reference")
    estado = serializers.CharField(source="status")
    class Meta:
        model = Work
        fields = ("id", "pedidoTrabalhoId", "referencia", "tipoId", "estado", "etapaAtualId", "etapas", "dentes", "materialClinica", "materialIds", "material", "atribuidoA", "motivoEspera", "estadoAntesEspera", "esperas", "criadoEm", "atualizadoEm", "concluidoEm")
    def validate_dentes(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("dentes deve ser uma lista.")
        return value

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request and is_clinic_user(request.user):
            data["etapaAtualId"] = ""
            data["etapas"] = []
            data["atribuidoA"] = None
            data["esperas"] = []
            data["estadoAntesEspera"] = None
        return data


class MaterialSerializer(serializers.ModelSerializer):
    nome = serializers.CharField(source="name")
    unidade = serializers.CharField(source="unit")
    stockMinimo = serializers.IntegerField(source="minimum_stock")
    lote = serializers.CharField(source="batch")
    class Meta:
        model = Material
        fields = ("id", "nome", "unidade", "stock", "stockMinimo", "lote")


class RequestSerializer(serializers.ModelSerializer):
    trabalhoId = serializers.CharField(source="work_id")
    motivo = serializers.CharField(source="reason")
    medicoId = serializers.CharField(source="doctor_id", required=False)
    termoAceiteEm = serializers.DateTimeField(source="consent_at", required=False)
    termoVersao = serializers.CharField(source="consent_version", required=False)
    criadoEm = serializers.DateTimeField(source="created_at", read_only=True)
    decididoPor = serializers.CharField(source="decided_by", allow_null=True, read_only=True)
    tipo = serializers.CharField(source="type")
    estado = serializers.CharField(source="status", required=False)
    class Meta:
        model = Request
        fields = ("id", "trabalhoId", "tipo", "estado", "motivo", "medicoId", "termoAceiteEm", "termoVersao", "criadoEm", "decididoPor")
    def validate_motivo(self, value):
        if not value.strip():
            raise serializers.ValidationError("A solicitação exige uma nota com o motivo.")
        return value


class NotificationSerializer(serializers.ModelSerializer):
    titulo = serializers.CharField(source="title")
    destinatarioId = serializers.CharField(source="recipient_id")
    mensagem = serializers.CharField(source="message")
    lida = serializers.BooleanField(source="read")
    criadoEm = serializers.DateTimeField(source="created_at", read_only=True)
    trabalhoId = serializers.CharField(source="work_id", allow_null=True, read_only=True)
    pedidoTrabalhoId = serializers.CharField(source="work_request_id", allow_null=True, read_only=True)
    class Meta:
        model = Notification
        fields = ("id", "destinatarioId", "titulo", "mensagem", "lida", "criadoEm", "trabalhoId", "pedidoTrabalhoId")


class NoteSerializer(serializers.ModelSerializer):
    trabalhoId = serializers.CharField(source="work_id")
    autorId = serializers.CharField(source="author_id", required=False, allow_blank=True)
    conteudo = serializers.CharField(source="content")
    visivelClinica = serializers.BooleanField(source="visible_to_clinic", required=False)
    criadoEm = serializers.DateTimeField(source="created_at", read_only=True)
    class Meta:
        model = Note
        fields = ("id", "trabalhoId", "autorId", "conteudo", "visivelClinica", "criadoEm")


class MessageSerializer(serializers.ModelSerializer):
    autorId = serializers.CharField(source="author_id", read_only=True)
    autorNome = serializers.CharField(source="author_name", read_only=True)
    criadoEm = serializers.DateTimeField(source="created_at", read_only=True)
    trabalhoId = serializers.CharField(source="work_id", allow_null=True, required=False)
    texto = serializers.CharField(source="text")
    class Meta:
        model = Message
        fields = ("id", "autorId", "autorNome", "texto", "criadoEm", "trabalhoId")
    def validate_texto(self, value):
        if not value.strip():
            raise serializers.ValidationError("A mensagem não pode estar vazia.")
        return value


class StlFileSerializer(serializers.ModelSerializer):
    nome = serializers.CharField(source="name", required=False, allow_blank=True)
    trabalhoId = serializers.CharField(source="work_id")
    tamanhoKb = serializers.IntegerField(source="size_kb", read_only=True)
    criadoEm = serializers.DateTimeField(source="created_at", read_only=True)
    downloadUrl = serializers.SerializerMethodField()
    class Meta:
        model = StlFile
        fields = ("id", "nome", "trabalhoId", "tamanhoKb", "criadoEm", "downloadUrl", "file")
        extra_kwargs = {"file": {"write_only": True}}
    def get_downloadUrl(self, obj):
        request = self.context.get("request")
        if request and obj.id:
            return request.build_absolute_uri(f"/api/ficheiros/{obj.id}/download/")
        return None
    def create(self, validated_data):
        uploaded = validated_data.get("file")
        if not uploaded or not uploaded.name.lower().endswith(".stl"):
            raise serializers.ValidationError({"file": "Apenas ficheiros .stl são aceites."})
        if uploaded.size > 100 * 1024 * 1024:
            raise serializers.ValidationError({"file": "O ficheiro não pode exceder 100 MB."})
        if not validated_data.get("name"):
            validated_data["name"] = uploaded.name
        validated_data["size_kb"] = max(1, uploaded.size // 1024)
        return super().create(validated_data)


class ContactInquirySerializer(serializers.ModelSerializer):
    nome = serializers.CharField(source="name")
    assunto = serializers.CharField(source="subject", required=False, allow_blank=True)
    mensagem = serializers.CharField(source="message")
    criadoEm = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = ContactInquiry
        fields = ("id", "nome", "email", "assunto", "mensagem", "criadoEm")

    def validate_nome(self, value):
        if not value.strip():
            raise serializers.ValidationError("Indique o seu nome ou o nome da clínica.")
        return value.strip()

    def validate_mensagem(self, value):
        if not value.strip():
            raise serializers.ValidationError("Descreva brevemente o trabalho ou pedido.")
        return value.strip()


class NewsletterSubscriptionSerializer(serializers.ModelSerializer):
    consentimento = serializers.BooleanField(source="consent")
    criadoEm = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = NewsletterSubscription
        fields = ("id", "email", "consentimento", "criadoEm")
        extra_kwargs = {"email": {"validators": []}}

    def validate_consentimento(self, value):
        if not value:
            raise serializers.ValidationError("Confirme a autorização de comunicações antes de subscrever.")
        return value
