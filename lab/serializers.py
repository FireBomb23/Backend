"""
O que é: Serializers DRF da app `lab` que validam e convertem os modelos da base de dados LabCD para JSON.
Para a defesa: Fazem a ponte entre o schema relacional em PostgreSQL (incluindo campos calculados e stored procedures) e os contratos esperados pelo portal web e app mobile.
"""

from pathlib import Path
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.files.storage import default_storage
from django.db import transaction
from rest_framework import serializers

from . import db_procedures
from .models import (
    Clinica,
    Cor,
    Dente,
    Encomenda,
    EtapaEncomenda,
    EtapaTrabalho,
    Ficheiro,
    Fotografia,
    GrupoDentes,
    GrupoDentesDente,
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
from .permissions import get_perfil


MAX_UPLOAD_BYTES = 100 * 1024 * 1024


class PerfilUtilizadorSerializer(serializers.ModelSerializer):
    user_id = serializers.PrimaryKeyRelatedField(source="user", queryset=User.objects.all())
    id_clinica = serializers.PrimaryKeyRelatedField(
        source="clinica",
        queryset=Clinica.objects.all(),
        allow_null=True,
        required=False,
    )
    id_medico = serializers.PrimaryKeyRelatedField(
        source="medico",
        queryset=Medico.objects.all(),
        allow_null=True,
        required=False,
    )

    class Meta:
        model = PerfilUtilizador
        fields = (
            "id_perfil",
            "user_id",
            "tipo_utilizador",
            "is_rececionista",
            "id_clinica",
            "id_medico",
        )


# Devolve os dados do utilizador autenticado já normalizados para o formato do portal (papel, nome, clinica/medico).
class AuthUserSerializer(serializers.ModelSerializer):
    perfil = serializers.SerializerMethodField()
    utilizadorId = serializers.SerializerMethodField()
    papel = serializers.SerializerMethodField()
    nome = serializers.SerializerMethodField()
    medicoId = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "is_superuser",
            "perfil",
            "utilizadorId",
            "papel",
            "nome",
            "medicoId",
        )

    def get_perfil(self, obj):
        perfil = get_perfil(obj)
        if not perfil:
            return None
        return {
            "id_perfil": perfil.id_perfil,
            "tipo_utilizador": perfil.tipo_utilizador,
            "is_rececionista": perfil.is_rececionista,
            "id_clinica": perfil.clinica_id,
            "id_medico": perfil.medico_id,
        }

    def get_utilizadorId(self, obj):
        perfil = get_perfil(obj)
        if perfil and perfil.tipo_utilizador == "CLIENTE" and perfil.clinica_id is not None:
            return str(perfil.clinica_id)
        return str(obj.id)

    def get_papel(self, obj):
        perfil = get_perfil(obj)
        if obj.is_superuser or (perfil and perfil.tipo_utilizador == "ADMIN"):
            return "admin"
        if perfil and perfil.tipo_utilizador == "COLABORADOR":
            return "tecnico"
        return "clinica"

    def get_nome(self, obj):
        perfil = get_perfil(obj)
        if perfil and perfil.tipo_utilizador == "CLIENTE" and perfil.clinica:
            return perfil.clinica.nome
        full_name = f"{obj.first_name} {obj.last_name}".strip()
        return full_name or obj.username

    def get_medicoId(self, obj):
        perfil = get_perfil(obj)
        if perfil and perfil.medico_id is not None:
            return str(perfil.medico_id)
        return None


# Cria um utilizador Django e o respetivo PerfilUtilizador numa única transação atómica (evita contas órfãs).
class RegistarUtilizadorSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=6)
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    tipo_utilizador = serializers.ChoiceField(choices=["ADMIN", "COLABORADOR", "CLIENTE"])
    is_rececionista = serializers.BooleanField(required=False, default=False)
    id_clinica = serializers.PrimaryKeyRelatedField(
        queryset=Clinica.objects.all(),
        required=False,
        allow_null=True,
        default=None,
    )
    id_medico = serializers.PrimaryKeyRelatedField(
        queryset=Medico.objects.all(),
        required=False,
        allow_null=True,
        default=None,
    )

    def validate_username(self, value):
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("Já existe um utilizador com este username.")
        return value

    def validate(self, attrs):
        if attrs["tipo_utilizador"] == "CLIENTE" and attrs.get("id_clinica") is None:
            raise serializers.ValidationError(
                {"id_clinica": "Um utilizador CLIENTE tem de estar associado a uma clínica."}
            )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        tipo = validated_data["tipo_utilizador"]
        user = User.objects.create_user(
            username=validated_data["username"],
            password=validated_data["password"],
            email=validated_data.get("email", ""),
            first_name=validated_data.get("first_name", ""),
            last_name=validated_data.get("last_name", ""),
            is_staff=(tipo == "ADMIN"),
        )
        PerfilUtilizador.objects.create(
            user=user,
            tipo_utilizador=tipo,
            is_rececionista=validated_data.get("is_rececionista", False),
            clinica=validated_data.get("id_clinica"),
            medico=validated_data.get("id_medico"),
        )
        return user


class ClinicaSerializer(serializers.ModelSerializer):
    ativa = serializers.SerializerMethodField()

    class Meta:
        model = Clinica
        fields = ("id_clinica", "nome", "nif", "morada", "telefone", "email", "ativa")

    def get_ativa(self, obj):
        try:
            return obj.config_portal.ativa
        except Exception:
            return True


# Recarrega o campo `idade` a partir da BD após criar/atualizar, porque é calculado/mantido no PostgreSQL.
class PacienteSerializer(serializers.ModelSerializer):
    idade = serializers.IntegerField(read_only=True)

    class Meta:
        model = Paciente
        fields = ("id_paciente", "nome", "data_nascimento", "idade", "genero", "contato")

    def create(self, validated_data):
        instance = super().create(validated_data)
        instance.refresh_from_db(fields=["idade"])
        return instance

    def update(self, instance, validated_data):
        instance = super().update(instance, validated_data)
        instance.refresh_from_db(fields=["idade"])
        return instance


class TipoTrabalhoSerializer(serializers.ModelSerializer):
    class Meta:
        model = TipoTrabalho
        fields = ("id_tipo_trabalho", "designacao", "descricao")


class MaterialSerializer(serializers.ModelSerializer):
    class Meta:
        model = Material
        fields = ("id_material", "designacao", "unidade_medida", "lote", "descricao")


class CorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cor
        fields = ("id_cor", "codigo", "designacao", "escala")


class DenteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Dente
        fields = ("id_dente", "numero_fdi", "designacao")


class MedicoSerializer(serializers.ModelSerializer):
    id_clinica = serializers.PrimaryKeyRelatedField(source="clinica", queryset=Clinica.objects.all())

    class Meta:
        model = Medico
        fields = ("id_medico", "nome", "especialidade", "contato", "id_clinica")


class EtapaEncomendaSerializer(serializers.ModelSerializer):
    id_encomenda = serializers.PrimaryKeyRelatedField(source="encomenda", queryset=Encomenda.objects.all())

    class Meta:
        model = EtapaEncomenda
        fields = ("id_etapa", "designacao", "ordem", "estado", "data_inicio", "data_fim", "id_encomenda")


class EtapaTrabalhoSerializer(serializers.ModelSerializer):
    id_trabalho = serializers.PrimaryKeyRelatedField(source="trabalho", queryset=Trabalho.objects.all())
    colaborador_id = serializers.PrimaryKeyRelatedField(
        source="colaborador",
        queryset=User.objects.all(),
        allow_null=True,
        required=False,
    )

    class Meta:
        model = EtapaTrabalho
        fields = (
            "id_etapa",
            "designacao",
            "ordem",
            "estado",
            "data_inicio",
            "data_fim",
            "id_trabalho",
            "colaborador_id",
        )


class EncomendaSerializer(serializers.ModelSerializer):
    id_medico = serializers.PrimaryKeyRelatedField(source="medico", queryset=Medico.objects.all())
    id_paciente = serializers.PrimaryKeyRelatedField(source="paciente", queryset=Paciente.objects.all())
    data_encomenda = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Encomenda
        fields = (
            "id_encomenda",
            "data_encomenda",
            "data_entrega",
            "data_prevista_entrega",
            "estado",
            "observacoes",
            "informacoes_clinicas",
            "id_medico",
            "id_paciente",
        )


# Valida os parâmetros recebidos pela API antes de invocar a stored procedure `criar_encomenda_completa`.
class CriarEncomendaCompletaSerializer(serializers.Serializer):
    id_medico = serializers.PrimaryKeyRelatedField(queryset=Medico.objects.all())
    id_paciente = serializers.PrimaryKeyRelatedField(queryset=Paciente.objects.all())
    data_prevista_entrega = serializers.DateField(required=False, allow_null=True, default=None)
    observacoes = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None)
    informacoes_clinicas = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None)
    id_tipo_trabalho = serializers.PrimaryKeyRelatedField(queryset=TipoTrabalho.objects.all())
    id_cor = serializers.PrimaryKeyRelatedField(
        queryset=Cor.objects.all(),
        required=False,
        allow_null=True,
        default=None,
    )
    descricao_trabalho = serializers.CharField(required=False, allow_blank=True, allow_null=True, default="")


# Inclui as etapas do trabalho e obtém os dentes FDI associados através da função SQL `dentes_do_trabalho`.
class TrabalhoSerializer(serializers.ModelSerializer):
    id_encomenda = serializers.PrimaryKeyRelatedField(source="encomenda", queryset=Encomenda.objects.all())
    id_tipo_trabalho = serializers.PrimaryKeyRelatedField(
        source="tipo_trabalho",
        queryset=TipoTrabalho.objects.all(),
    )
    id_cor = serializers.PrimaryKeyRelatedField(
        source="cor",
        queryset=Cor.objects.all(),
        allow_null=True,
        required=False,
    )
    colaborador_atual_id = serializers.PrimaryKeyRelatedField(
        source="colaborador_atual",
        queryset=User.objects.all(),
        allow_null=True,
        required=False,
    )
    dentes_fdi = serializers.SerializerMethodField()
    etapas = EtapaTrabalhoSerializer(many=True, read_only=True)

    class Meta:
        model = Trabalho
        fields = (
            "id_trabalho",
            "descricao",
            "material",
            "estado",
            "percentagem_conclusao",
            "data_inicio",
            "data_conclusao",
            "notas_adicionais",
            "id_encomenda",
            "id_tipo_trabalho",
            "id_cor",
            "aceite",
            "data_limite",
            "motivo_standby",
            "colaborador_atual_id",
            "dentes_fdi",
            "etapas",
        )

    def get_dentes_fdi(self, obj):
        return db_procedures.dentes_do_trabalho(obj.id_trabalho)


class GrupoDentesSerializer(serializers.ModelSerializer):
    id_material = serializers.PrimaryKeyRelatedField(
        source="material",
        queryset=Material.objects.all(),
        allow_null=True,
        required=False,
    )
    id_cor = serializers.PrimaryKeyRelatedField(
        source="cor",
        queryset=Cor.objects.all(),
        allow_null=True,
        required=False,
    )
    id_trabalho = serializers.PrimaryKeyRelatedField(
        source="trabalho",
        queryset=Trabalho.objects.all(),
        allow_null=True,
        required=False,
    )
    dentes_fdi = serializers.SerializerMethodField()

    class Meta:
        model = GrupoDentes
        fields = (
            "id_grupo",
            "designacao",
            "observacoes",
            "id_material",
            "id_cor",
            "id_trabalho",
            "dentes_fdi",
        )

    def get_dentes_fdi(self, obj):
        return list(
            GrupoDentesDente.objects.filter(grupo=obj)
            .select_related("dente")
            .order_by("dente__numero_fdi")
            .values_list("dente__numero_fdi", flat=True)
        )


class AssociarDentesSerializer(serializers.Serializer):
    numeros_fdi = serializers.ListField(
        child=serializers.IntegerField(),
        allow_empty=False,
    )


class TrabalhoMaterialSerializer(serializers.ModelSerializer):
    id_trabalho = serializers.PrimaryKeyRelatedField(source="trabalho", queryset=Trabalho.objects.all())
    id_material = serializers.PrimaryKeyRelatedField(source="material", queryset=Material.objects.all())
    material_designacao = serializers.CharField(source="material.designacao", read_only=True)
    unidade_medida = serializers.CharField(source="material.unidade_medida", read_only=True)

    class Meta:
        model = TrabalhoMaterial
        fields = (
            "id_trabalho_material",
            "quantidade",
            "observacoes",
            "id_trabalho",
            "id_material",
            "material_designacao",
            "unidade_medida",
        )


# Suporta upload multipart (guardado com UUID para evitar colisões) e aliases camelCase (`trabalhoId`, `downloadUrl`) para o frontend.
class FicheiroSerializer(serializers.ModelSerializer):
    id = serializers.SerializerMethodField()
    trabalhoId = serializers.SerializerMethodField()
    id_trabalho = serializers.PrimaryKeyRelatedField(source="trabalho", queryset=Trabalho.objects.all())
    nome = serializers.CharField(max_length=150, required=False, allow_blank=True)
    formato = serializers.CharField(max_length=20, required=False, allow_blank=True, allow_null=True)
    caminho = serializers.CharField(required=False, allow_blank=True)
    file = serializers.FileField(write_only=True, required=False)
    download_url = serializers.SerializerMethodField()
    downloadUrl = serializers.SerializerMethodField()
    tamanhoKb = serializers.SerializerMethodField()

    class Meta:
        model = Ficheiro
        fields = (
            "id",
            "id_ficheiro",
            "nome",
            "formato",
            "caminho",
            "id_trabalho",
            "trabalhoId",
            "tamanhoKb",
            "file",
            "download_url",
            "downloadUrl",
        )

    def to_internal_value(self, data):
        if hasattr(data, "copy"):
            data = data.copy()
        elif isinstance(data, dict):
            data = dict(data)
        if "trabalhoId" in data and "id_trabalho" not in data:
            data["id_trabalho"] = data["trabalhoId"]
        return super().to_internal_value(data)

    def get_id(self, obj):
        return str(obj.id_ficheiro)

    def get_trabalhoId(self, obj):
        return str(obj.trabalho_id)

    def get_tamanhoKb(self, obj):
        try:
            norm_path = db_procedures.normalize_media_path(obj.caminho)
            if norm_path and default_storage.exists(norm_path):
                return max(1, default_storage.size(norm_path) // 1024)
        except Exception:
            pass
        return 0

    def get_download_url(self, obj):
        request = self.context.get("request")
        if request and obj.id_ficheiro:
            return request.build_absolute_uri(f"/api/ficheiros/{obj.id_ficheiro}/download/")
        return None

    def get_downloadUrl(self, obj):
        return self.get_download_url(obj)

    def validate_file(self, uploaded):
        if uploaded.size > MAX_UPLOAD_BYTES:
            raise serializers.ValidationError("O ficheiro não pode exceder 100 MB.")
        return uploaded

    def validate(self, attrs):
        uploaded = attrs.get("file")
        if not uploaded and not (attrs.get("caminho") and attrs.get("nome")):
            raise serializers.ValidationError(
                "Envie um ficheiro multipart ('file') ou indique 'nome' e 'caminho'."
            )
        return attrs

    def create(self, validated_data):
        uploaded = validated_data.pop("file", None)
        if uploaded is not None:
            safe_name = Path(uploaded.name).name
            rel_path = default_storage.save(f"lab/ficheiros/{uuid4().hex}_{safe_name}", uploaded)
            validated_data["caminho"] = rel_path
            if not validated_data.get("nome"):
                validated_data["nome"] = safe_name[:150]
            if not validated_data.get("formato"):
                validated_data["formato"] = Path(safe_name).suffix.lstrip(".").lower()[:20] or None
        return super().create(validated_data)


class FotografiaSerializer(serializers.ModelSerializer):
    id_trabalho = serializers.PrimaryKeyRelatedField(source="trabalho", queryset=Trabalho.objects.all())
    caminho = serializers.CharField(required=False, allow_blank=True)
    data_upload = serializers.DateTimeField(read_only=True)
    file = serializers.FileField(write_only=True, required=False)
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = Fotografia
        fields = ("id_fotografia", "caminho", "data_upload", "id_trabalho", "file", "download_url")

    def get_download_url(self, obj):
        request = self.context.get("request")
        if request and obj.id_fotografia:
            return request.build_absolute_uri(f"/api/fotografias/{obj.id_fotografia}/download/")
        return None

    def validate_file(self, uploaded):
        if uploaded.size > MAX_UPLOAD_BYTES:
            raise serializers.ValidationError("A fotografia não pode exceder 100 MB.")
        return uploaded

    def validate(self, attrs):
        if not attrs.get("file") and not attrs.get("caminho"):
            raise serializers.ValidationError(
                "Envie uma imagem multipart ('file') ou indique 'caminho'."
            )
        return attrs

    def create(self, validated_data):
        uploaded = validated_data.pop("file", None)
        if uploaded is not None:
            safe_name = Path(uploaded.name).name
            rel_path = default_storage.save(f"lab/fotografias/{uuid4().hex}_{safe_name}", uploaded)
            validated_data["caminho"] = rel_path
        return super().create(validated_data)


class HistoricoAlteracaoSerializer(serializers.ModelSerializer):
    id_encomenda = serializers.PrimaryKeyRelatedField(source="encomenda", read_only=True)

    class Meta:
        model = HistoricoAlteracao
        fields = (
            "id_alteracao",
            "data_alteracao",
            "tipo_alteracao",
            "descricao",
            "utilizador_responsavel",
            "id_encomenda",
        )


# Aceita `trabalhoId` e `visivelClinica` em camelCase além dos nomes nativos em snake_case da BD.
class NotaTrabalhoSerializer(serializers.ModelSerializer):
    id = serializers.SerializerMethodField()
    trabalhoId = serializers.SerializerMethodField()
    id_trabalho = serializers.PrimaryKeyRelatedField(source="trabalho", queryset=Trabalho.objects.all())
    autor_id = serializers.IntegerField(read_only=True)
    autorId = serializers.SerializerMethodField()
    autor_username = serializers.CharField(source="autor.username", read_only=True)
    visivelClinica = serializers.SerializerMethodField()
    data_criacao = serializers.DateTimeField(read_only=True)

    class Meta:
        model = NotaTrabalho
        fields = (
            "id",
            "id_nota",
            "id_trabalho",
            "trabalhoId",
            "autor_id",
            "autorId",
            "autor_username",
            "conteudo",
            "visivel_cliente",
            "visivelClinica",
            "data_criacao",
        )

    def to_internal_value(self, data):
        if hasattr(data, "copy"):
            data = data.copy()
        elif isinstance(data, dict):
            data = dict(data)
        if "trabalhoId" in data and "id_trabalho" not in data:
            data["id_trabalho"] = data["trabalhoId"]
        if "visivelClinica" in data and "visivel_cliente" not in data:
            data["visivel_cliente"] = data["visivelClinica"]
        return super().to_internal_value(data)

    def get_id(self, obj):
        return str(obj.id_nota)

    def get_trabalhoId(self, obj):
        return str(obj.trabalho_id)

    def get_autorId(self, obj):
        return str(obj.autor_id)

    def get_visivelClinica(self, obj):
        return obj.visivel_cliente


class NotificacaoSerializer(serializers.ModelSerializer):
    user_id = serializers.PrimaryKeyRelatedField(source="user", queryset=User.objects.all())
    id_trabalho = serializers.PrimaryKeyRelatedField(
        source="trabalho",
        queryset=Trabalho.objects.all(),
        allow_null=True,
        required=False,
    )
    data_criacao = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Notificacao
        fields = (
            "id_notificacao",
            "user_id",
            "id_trabalho",
            "mensagem",
            "lida",
            "data_criacao",
        )
