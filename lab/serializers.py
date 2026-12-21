"""
Serializers explícitos em Django REST Framework (ABD — Aula 12).

Usam `serializers.Serializer` (sem `ModelSerializer` nem modelos ORM),
convertendo dicionários vindos de `lab/basededados.py` para JSON e validando
os dados de entrada nos pedidos HTTP.
"""

from rest_framework import serializers


class ClinicaSerializer(serializers.Serializer):
    id_clinica = serializers.IntegerField(read_only=True)
    nome = serializers.CharField(max_length=150)
    nif = serializers.CharField(max_length=20)
    morada = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    telefone = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    email = serializers.EmailField(required=False, allow_blank=True, allow_null=True)
    ativa = serializers.BooleanField(required=False, default=True)
    validada = serializers.BooleanField(required=False, default=True)
    faturacao = serializers.CharField(required=False, default="Mensal")


class MedicoSerializer(serializers.Serializer):
    id_medico = serializers.IntegerField(read_only=True)
    nome = serializers.CharField(max_length=150)
    especialidade = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    contato = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    id_clinica = serializers.IntegerField()
    clinica_nome = serializers.CharField(read_only=True, required=False)


class PacienteSerializer(serializers.Serializer):
    id_paciente = serializers.IntegerField(read_only=True)
    nome = serializers.CharField(max_length=150)
    data_nascimento = serializers.DateField(required=False, allow_null=True)
    idade = serializers.IntegerField(read_only=True, required=False, allow_null=True)
    genero = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    contato = serializers.CharField(required=False, allow_blank=True, allow_null=True)


class MaterialSerializer(serializers.Serializer):
    id_material = serializers.IntegerField(read_only=True)
    designacao = serializers.CharField(max_length=120)
    unidade_medida = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    lote = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    descricao = serializers.CharField(required=False, allow_blank=True, allow_null=True)


class EncomendaCompletaInputSerializer(serializers.Serializer):
    id_medico = serializers.IntegerField()
    id_paciente = serializers.IntegerField()
    data_prevista_entrega = serializers.DateField(required=False, allow_null=True)
    observacoes = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    informacoes_clinicas = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    id_tipo_trabalho = serializers.IntegerField()
    id_cor = serializers.IntegerField(required=False, allow_null=True)
    descricao_trabalho = serializers.CharField(required=False, allow_blank=True, allow_null=True)


class EtapaTrabalhoSerializer(serializers.Serializer):
    id_etapa = serializers.IntegerField(read_only=True)
    designacao = serializers.CharField(max_length=120)
    ordem = serializers.IntegerField()
    estado = serializers.CharField(max_length=40, required=False, default="Pendente")
    data_inicio = serializers.DateTimeField(read_only=True, required=False, allow_null=True)
    data_fim = serializers.DateTimeField(read_only=True, required=False, allow_null=True)
    id_trabalho = serializers.IntegerField()
    colaborador_id = serializers.IntegerField(required=False, allow_null=True)


class NotaTrabalhoSerializer(serializers.Serializer):
    id_nota = serializers.IntegerField(read_only=True)
    id_trabalho = serializers.IntegerField()
    autor_id = serializers.IntegerField(read_only=True)
    conteudo = serializers.CharField()
    visivel_cliente = serializers.BooleanField(required=False, default=False)
    data_criacao = serializers.DateTimeField(read_only=True, required=False)


class ContactoPublicoSerializer(serializers.Serializer):
    nome = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    assunto = serializers.CharField(max_length=180, required=False, default="Contacto Web")
    mensagem = serializers.CharField()


class NewsletterSerializer(serializers.Serializer):
    email = serializers.EmailField()
    consentimento = serializers.BooleanField(required=False, default=True)
