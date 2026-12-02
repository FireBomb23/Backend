"""Modelos da app `lab`: espelham as tabelas PostgreSQL do laboratório.

PARA A DEFESA
- Quase todos os modelos têm `managed = False`: o Django NÃO cria nem altera
  estas tabelas. Quem as cria são os scripts SQL da pasta `database/`
  (as chaves, CHECKs, triggers e vistas ficam na base de dados).
- Os nomes das tabelas (`db_table`) e das colunas são os do SQL, em português.
- O perfil (PerfilUtilizador) liga cada utilizador do Django a um tipo:
  ADMIN, COLABORADOR ou CLIENTE (clínica).
- As tabelas do portal (mensagens, solicitações, notificações, newsletter,
  códigos de recuperação) vêm do script 07_tabelas_portal.sql.
"""

from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Now


class Clinica(models.Model):
    id_clinica = models.AutoField(primary_key=True)
    nome = models.CharField(max_length=100)
    nif = models.CharField(max_length=20, unique=True)
    morada = models.CharField(max_length=200, null=True, blank=True)
    telefone = models.CharField(max_length=20, null=True, blank=True)
    email = models.EmailField(max_length=100, null=True, blank=True)

    class Meta:
        managed = False
        db_table = "clinicas"
        verbose_name = "Clínica"
        verbose_name_plural = "Clínicas"
        ordering = ["nome"]

    def __str__(self):
        return f"{self.nome} ({self.nif})"


class Paciente(models.Model):
    id_paciente = models.AutoField(primary_key=True)
    nome = models.CharField(max_length=100)
    data_nascimento = models.DateField(null=True, blank=True)
    idade = models.IntegerField(null=True, blank=True)
    genero = models.CharField(max_length=20, null=True, blank=True)
    contato = models.CharField(max_length=50, null=True, blank=True)

    class Meta:
        managed = False
        db_table = "pacientes"
        verbose_name = "Paciente"
        verbose_name_plural = "Pacientes"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class TipoTrabalho(models.Model):
    id_tipo_trabalho = models.AutoField(primary_key=True)
    designacao = models.CharField(max_length=100)
    descricao = models.TextField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "tipos_trabalho"
        verbose_name = "Tipo de Trabalho"
        verbose_name_plural = "Tipos de Trabalho"
        ordering = ["designacao"]

    def __str__(self):
        return self.designacao


class Material(models.Model):
    id_material = models.AutoField(primary_key=True)
    designacao = models.CharField(max_length=100)
    unidade_medida = models.CharField(max_length=20, null=True, blank=True)
    lote = models.CharField(max_length=50, null=True, blank=True)
    descricao = models.TextField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "materiais"
        verbose_name = "Material"
        verbose_name_plural = "Materiais"
        ordering = ["designacao"]

    def __str__(self):
        return self.designacao


class Cor(models.Model):
    id_cor = models.AutoField(primary_key=True)
    codigo = models.CharField(max_length=20)
    designacao = models.CharField(max_length=100, null=True, blank=True)
    escala = models.CharField(max_length=50, null=True, blank=True)

    class Meta:
        managed = False
        db_table = "cores"
        verbose_name = "Cor"
        verbose_name_plural = "Cores"
        ordering = ["codigo"]

    def __str__(self):
        return f"{self.codigo} ({self.escala})" if self.escala else self.codigo


class Dente(models.Model):
    id_dente = models.AutoField(primary_key=True)
    numero_fdi = models.IntegerField(unique=True)
    designacao = models.CharField(max_length=100, null=True, blank=True)

    class Meta:
        managed = False
        db_table = "dentes"
        verbose_name = "Dente"
        verbose_name_plural = "Dentes"
        ordering = ["numero_fdi"]

    def __str__(self):
        return f"FDI {self.numero_fdi}"


class Medico(models.Model):
    id_medico = models.AutoField(primary_key=True)
    nome = models.CharField(max_length=100)
    especialidade = models.CharField(max_length=100, null=True, blank=True)
    contato = models.CharField(max_length=50, null=True, blank=True)
    clinica = models.ForeignKey(
        Clinica,
        db_column="id_clinica",
        on_delete=models.RESTRICT,
        related_name="medicos",
    )

    class Meta:
        managed = False
        db_table = "medicos"
        verbose_name = "Médico"
        verbose_name_plural = "Médicos"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Encomenda(models.Model):
    id_encomenda = models.AutoField(primary_key=True)
    data_encomenda = models.DateTimeField(db_default=Now(), null=True, blank=True)
    data_entrega = models.DateField(null=True, blank=True)
    data_prevista_entrega = models.DateField(null=True, blank=True)
    estado = models.CharField(max_length=50, default="Pendente")
    observacoes = models.TextField(null=True, blank=True)
    informacoes_clinicas = models.TextField(null=True, blank=True)
    medico = models.ForeignKey(
        Medico,
        db_column="id_medico",
        on_delete=models.RESTRICT,
        related_name="encomendas",
    )
    paciente = models.ForeignKey(
        Paciente,
        db_column="id_paciente",
        on_delete=models.RESTRICT,
        related_name="encomendas",
    )

    class Meta:
        managed = False
        db_table = "encomendas"
        verbose_name = "Encomenda"
        verbose_name_plural = "Encomendas"
        ordering = ["-id_encomenda"]

    def __str__(self):
        return f"Encomenda #{self.id_encomenda} ({self.estado})"


class Trabalho(models.Model):
    id_trabalho = models.AutoField(primary_key=True)
    descricao = models.TextField(null=True, blank=True)
    material = models.CharField(max_length=100, null=True, blank=True)
    estado = models.CharField(max_length=50, default="Em Curso")
    percentagem_conclusao = models.IntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    data_inicio = models.DateField(null=True, blank=True)
    data_conclusao = models.DateField(null=True, blank=True)
    notas_adicionais = models.TextField(null=True, blank=True)
    encomenda = models.ForeignKey(
        Encomenda,
        db_column="id_encomenda",
        on_delete=models.CASCADE,
        related_name="trabalhos",
    )
    tipo_trabalho = models.ForeignKey(
        TipoTrabalho,
        db_column="id_tipo_trabalho",
        on_delete=models.RESTRICT,
        related_name="trabalhos",
    )
    cor = models.ForeignKey(
        Cor,
        db_column="id_cor",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="trabalhos",
    )
    aceite = models.BooleanField(default=False)
    data_limite = models.DateField(null=True, blank=True)
    motivo_standby = models.TextField(null=True, blank=True)
    colaborador_atual = models.ForeignKey(
        User,
        db_column="colaborador_atual_id",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="trabalhos_atribuidos",
    )

    class Meta:
        managed = False
        db_table = "trabalhos"
        verbose_name = "Trabalho"
        verbose_name_plural = "Trabalhos"
        ordering = ["-id_trabalho"]

    def __str__(self):
        return f"Trabalho #{self.id_trabalho} ({self.estado})"


class GrupoDentes(models.Model):
    id_grupo = models.AutoField(primary_key=True)
    designacao = models.CharField(max_length=100)
    observacoes = models.TextField(null=True, blank=True)
    material = models.ForeignKey(
        Material,
        db_column="id_material",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="grupos_dentes",
    )
    cor = models.ForeignKey(
        Cor,
        db_column="id_cor",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="grupos_dentes",
    )
    trabalho = models.ForeignKey(
        Trabalho,
        db_column="id_trabalho",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="grupos_dentes",
    )
    dentes = models.ManyToManyField(Dente, through="GrupoDentesDente", related_name="grupos")

    class Meta:
        managed = False
        db_table = "grupos_dentes"
        verbose_name = "Grupo de Dentes"
        verbose_name_plural = "Grupos de Dentes"
        ordering = ["id_grupo"]

    def __str__(self):
        return self.designacao


class GrupoDentesDente(models.Model):
    id_grupo_dente = models.AutoField(primary_key=True)
    grupo = models.ForeignKey(
        GrupoDentes,
        db_column="id_grupo",
        on_delete=models.CASCADE,
        related_name="dentes_associados",
    )
    dente = models.ForeignKey(
        Dente,
        db_column="id_dente",
        on_delete=models.CASCADE,
        related_name="grupos_associados",
    )

    class Meta:
        managed = False
        db_table = "grupos_dentes_dentes"
        unique_together = (("grupo", "dente"),)
        verbose_name = "Dente do Grupo"
        verbose_name_plural = "Dentes dos Grupos"

    def __str__(self):
        return f"{self.grupo_id} -> {self.dente_id}"


class TrabalhoMaterial(models.Model):
    id_trabalho_material = models.AutoField(primary_key=True)
    quantidade = models.DecimalField(max_digits=10, decimal_places=2)
    observacoes = models.TextField(null=True, blank=True)
    trabalho = models.ForeignKey(
        Trabalho,
        db_column="id_trabalho",
        on_delete=models.CASCADE,
        related_name="materiais_consumidos",
    )
    material = models.ForeignKey(
        Material,
        db_column="id_material",
        on_delete=models.RESTRICT,
        related_name="consumos",
    )

    class Meta:
        managed = False
        db_table = "trabalhos_materiais"
        verbose_name = "Material do Trabalho"
        verbose_name_plural = "Materiais dos Trabalhos"

    def __str__(self):
        return f"Trabalho #{self.trabalho_id} - {self.material_id}"


class EtapaEncomenda(models.Model):
    id_etapa = models.AutoField(primary_key=True)
    designacao = models.CharField(max_length=100)
    ordem = models.IntegerField()
    estado = models.CharField(max_length=50, default="Pendente")
    data_inicio = models.DateTimeField(null=True, blank=True)
    data_fim = models.DateTimeField(null=True, blank=True)
    encomenda = models.ForeignKey(
        Encomenda,
        db_column="id_encomenda",
        on_delete=models.CASCADE,
        related_name="etapas",
    )

    class Meta:
        managed = False
        db_table = "etapas_encomendas"
        verbose_name = "Etapa da Encomenda"
        verbose_name_plural = "Etapas das Encomendas"
        ordering = ["encomenda_id", "ordem"]

    def __str__(self):
        return f"{self.ordem}. {self.designacao} ({self.estado})"


class EtapaTrabalho(models.Model):
    id_etapa = models.AutoField(primary_key=True)
    designacao = models.CharField(max_length=100)
    ordem = models.IntegerField()
    estado = models.CharField(max_length=50, default="Pendente")
    data_inicio = models.DateTimeField(null=True, blank=True)
    data_fim = models.DateTimeField(null=True, blank=True)
    trabalho = models.ForeignKey(
        Trabalho,
        db_column="id_trabalho",
        on_delete=models.CASCADE,
        related_name="etapas",
    )
    colaborador = models.ForeignKey(
        User,
        db_column="colaborador_id",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="etapas_realizadas",
    )

    class Meta:
        managed = False
        db_table = "etapas_trabalho"
        verbose_name = "Etapa do Trabalho"
        verbose_name_plural = "Etapas dos Trabalhos"
        ordering = ["trabalho_id", "ordem"]

    def __str__(self):
        return f"{self.ordem}. {self.designacao} ({self.estado})"


class Ficheiro(models.Model):
    id_ficheiro = models.AutoField(primary_key=True)
    nome = models.CharField(max_length=150)
    formato = models.CharField(max_length=20, null=True, blank=True)
    caminho = models.TextField()
    trabalho = models.ForeignKey(
        Trabalho,
        db_column="id_trabalho",
        on_delete=models.CASCADE,
        related_name="ficheiros",
    )

    class Meta:
        managed = False
        db_table = "ficheiros"
        verbose_name = "Ficheiro"
        verbose_name_plural = "Ficheiros"
        ordering = ["-id_ficheiro"]

    def __str__(self):
        return self.nome


class Fotografia(models.Model):
    id_fotografia = models.AutoField(primary_key=True)
    caminho = models.TextField()
    data_upload = models.DateTimeField(db_default=Now(), null=True, blank=True)
    trabalho = models.ForeignKey(
        Trabalho,
        db_column="id_trabalho",
        on_delete=models.CASCADE,
        related_name="fotografias",
    )

    class Meta:
        managed = False
        db_table = "fotografias"
        verbose_name = "Fotografia"
        verbose_name_plural = "Fotografias"
        ordering = ["-id_fotografia"]

    def __str__(self):
        return f"Fotografia #{self.id_fotografia}"


class HistoricoAlteracao(models.Model):
    id_alteracao = models.AutoField(primary_key=True)
    data_alteracao = models.DateTimeField(db_default=Now(), null=True, blank=True)
    tipo_alteracao = models.CharField(max_length=50)
    descricao = models.TextField(null=True, blank=True)
    utilizador_responsavel = models.CharField(max_length=100, null=True, blank=True)
    encomenda = models.ForeignKey(
        Encomenda,
        db_column="id_encomenda",
        on_delete=models.CASCADE,
        related_name="historico",
    )

    class Meta:
        managed = False
        db_table = "historico_alteracoes"
        verbose_name = "Histórico de Alteração"
        verbose_name_plural = "Histórico de Alterações"
        ordering = ["-id_alteracao"]

    def __str__(self):
        return f"[{self.tipo_alteracao}] Encomenda #{self.encomenda_id}"


class PerfilUtilizador(models.Model):
    TIPO_CHOICES = [
        ("ADMIN", "Administrador"),
        ("COLABORADOR", "Colaborador"),
        ("CLIENTE", "Cliente / Clínica"),
    ]

    id_perfil = models.AutoField(primary_key=True)
    user = models.OneToOneField(
        User,
        db_column="user_id",
        on_delete=models.CASCADE,
        related_name="perfil",
    )
    tipo_utilizador = models.CharField(max_length=20, choices=TIPO_CHOICES)
    is_rececionista = models.BooleanField(default=False)
    clinica = models.ForeignKey(
        Clinica,
        db_column="id_clinica",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="perfis",
    )
    medico = models.ForeignKey(
        Medico,
        db_column="id_medico",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="perfis",
    )

    class Meta:
        managed = False
        db_table = "perfil_utilizador"
        verbose_name = "Perfil de Utilizador"
        verbose_name_plural = "Perfis de Utilizador"

    def __str__(self):
        return f"{self.user.username} ({self.tipo_utilizador})"


class NotaTrabalho(models.Model):
    id_nota = models.AutoField(primary_key=True)
    trabalho = models.ForeignKey(
        Trabalho,
        db_column="id_trabalho",
        on_delete=models.CASCADE,
        related_name="notas",
    )
    autor = models.ForeignKey(
        User,
        db_column="autor_id",
        on_delete=models.RESTRICT,
        related_name="notas_criadas",
    )
    conteudo = models.TextField()
    visivel_cliente = models.BooleanField(default=False)
    data_criacao = models.DateTimeField(db_default=Now(), null=True, blank=True)

    class Meta:
        managed = False
        db_table = "notas_trabalho"
        verbose_name = "Nota do Trabalho"
        verbose_name_plural = "Notas dos Trabalhos"
        ordering = ["-id_nota"]

    def __str__(self):
        return f"Nota #{self.id_nota} - Trabalho #{self.trabalho_id}"


class Notificacao(models.Model):
    id_notificacao = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        User,
        db_column="user_id",
        on_delete=models.CASCADE,
        related_name="notificacoes",
    )
    trabalho = models.ForeignKey(
        Trabalho,
        db_column="id_trabalho",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notificacoes",
    )
    mensagem = models.TextField()
    lida = models.BooleanField(default=False)
    data_criacao = models.DateTimeField(db_default=Now(), null=True, blank=True)

    class Meta:
        managed = False
        db_table = "notificacoes"
        verbose_name = "Notificação"
        verbose_name_plural = "Notificações"
        ordering = ["-id_notificacao"]

    def __str__(self):
        return f"Notificação #{self.id_notificacao} -> {self.user.username}"


class ClinicaConfigPortal(models.Model):
    clinica = models.OneToOneField(
        Clinica,
        db_column="id_clinica",
        primary_key=True,
        on_delete=models.CASCADE,
        related_name="config_portal",
    )
    ativa = models.BooleanField(default=True)
    validada = models.BooleanField(default=True)
    faturacao = models.CharField(max_length=80, default="Mensal")

    class Meta:
        managed = False
        db_table = "clinicas_config_portal"
        verbose_name = "Configuração Portal Clínica"
        verbose_name_plural = "Configurações Portal Clínicas"

    def __str__(self):
        return f"Config {self.clinica_id} (ativa={self.ativa})"


class MedicoAcessoOmd(models.Model):
    id_acesso = models.AutoField(primary_key=True)
    medico = models.OneToOneField(
        Medico,
        db_column="id_medico",
        on_delete=models.CASCADE,
        related_name="acesso_omd",
    )
    numero_ordem = models.CharField(max_length=40, unique=True)
    pin = models.CharField(max_length=128)
    ativo = models.BooleanField(default=True)

    class Meta:
        managed = False
        db_table = "medicos_acesso_omd"
        verbose_name = "Acesso OMD Médico"
        verbose_name_plural = "Acessos OMD Médicos"

    def __str__(self):
        return f"{self.numero_ordem} (Médico #{self.medico_id})"


class SolicitacaoTrabalho(models.Model):
    TIPO_CHOICES = [
        ("conserto", "Conserto"),
        ("reabertura", "Reabertura"),
        ("cancelamento", "Cancelamento"),
    ]
    ESTADO_CHOICES = [
        ("pendente", "Pendente"),
        ("aceite", "Aceite"),
        ("recusada", "Recusada"),
    ]

    id_solicitacao = models.AutoField(primary_key=True)
    trabalho = models.ForeignKey(
        Trabalho,
        db_column="id_trabalho",
        on_delete=models.CASCADE,
        related_name="solicitacoes",
    )
    medico = models.ForeignKey(
        Medico,
        db_column="id_medico",
        on_delete=models.RESTRICT,
        related_name="solicitacoes",
    )
    tipo = models.CharField(max_length=40, choices=TIPO_CHOICES)
    estado = models.CharField(max_length=40, choices=ESTADO_CHOICES, default="pendente")
    motivo = models.TextField()
    termo_aceite_em = models.DateTimeField(db_default=Now())
    termo_versao = models.CharField(max_length=40, default="2026.1")
    decidido_por = models.ForeignKey(
        User,
        db_column="decidido_por_id",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="solicitacoes_decididas",
    )
    data_criacao = models.DateTimeField(db_default=Now())

    class Meta:
        managed = False
        db_table = "solicitacoes_trabalho"
        verbose_name = "Solicitação de Trabalho"
        verbose_name_plural = "Solicitações de Trabalhos"
        ordering = ["-id_solicitacao"]

    def __str__(self):
        return f"{self.tipo} #{self.id_solicitacao} ({self.estado})"


class MensagemPortal(models.Model):
    id_mensagem = models.AutoField(primary_key=True)
    autor = models.ForeignKey(
        User,
        db_column="autor_id",
        on_delete=models.CASCADE,
        related_name="mensagens_portal",
    )
    autor_nome = models.CharField(max_length=160)
    texto = models.TextField()
    trabalho = models.ForeignKey(
        Trabalho,
        db_column="id_trabalho",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mensagens_portal",
    )
    clinica = models.ForeignKey(
        Clinica,
        db_column="id_clinica",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mensagens_portal",
    )
    data_criacao = models.DateTimeField(db_default=Now())

    class Meta:
        managed = False
        db_table = "mensagens_portal"
        verbose_name = "Mensagem Portal"
        verbose_name_plural = "Mensagens Portal"
        ordering = ["-id_mensagem"]

    def __str__(self):
        return f"Msg #{self.id_mensagem} por {self.autor_nome}"


class ContactoPublico(models.Model):
    id_contacto = models.AutoField(primary_key=True)
    nome = models.CharField(max_length=160)
    email = models.EmailField(max_length=254)
    assunto = models.CharField(max_length=120, default="Outro")
    mensagem = models.TextField()
    data_criacao = models.DateTimeField(db_default=Now())

    class Meta:
        managed = False
        db_table = "contactos_publicos"
        verbose_name = "Contacto Público"
        verbose_name_plural = "Contactos Públicos"
        ordering = ["-id_contacto"]

    def __str__(self):
        return f"{self.nome} ({self.assunto})"


class NewsletterSubscricao(models.Model):
    id_subscricao = models.AutoField(primary_key=True)
    email = models.EmailField(max_length=254, unique=True)
    consentimento = models.BooleanField(default=True)
    data_criacao = models.DateTimeField(db_default=Now())

    class Meta:
        managed = False
        db_table = "newsletter_subscricoes"
        verbose_name = "Subscrição Newsletter"
        verbose_name_plural = "Subscrições Newsletter"
        ordering = ["-id_subscricao"]

    def __str__(self):
        return self.email


class CodigoRecuperacaoPassword(models.Model):
    id_codigo = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        User,
        db_column="user_id",
        on_delete=models.CASCADE,
        related_name="codigos_recuperacao",
    )
    code_hash = models.CharField(max_length=64)
    expira_em = models.DateTimeField()
    usado = models.BooleanField(default=False)
    data_criacao = models.DateTimeField(db_default=Now())

    class Meta:
        managed = False
        db_table = "codigos_recuperacao_password"
        verbose_name = "Código Recuperação Password"
        verbose_name_plural = "Códigos Recuperação Password"
        ordering = ["-id_codigo"]

    def __str__(self):
        return f"Código #{self.id_codigo} ({self.user.username})"
