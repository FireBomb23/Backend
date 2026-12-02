"""
O que é: Registo e configuração de todos os modelos LabCD no painel administrativo nativo do Django (`/admin/`).
Para a defesa: Permite à equipa gerir clínicas, médicos, encomendas, trabalhos e auditoria diretamente no backoffice, respeitando campos calculados e registos imutáveis.
"""

from django.contrib import admin

from .models import (
    Clinica,
    ClinicaConfigPortal,
    CodigoRecuperacaoPassword,
    ContactoPublico,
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
    MedicoAcessoOmd,
    MensagemPortal,
    NewsletterSubscricao,
    NotaTrabalho,
    Notificacao,
    Paciente,
    PerfilUtilizador,
    SolicitacaoTrabalho,
    TipoTrabalho,
    Trabalho,
    TrabalhoMaterial,
)


@admin.register(Clinica)
class ClinicaAdmin(admin.ModelAdmin):
    list_display = ("id_clinica", "nome", "nif", "telefone", "email")
    search_fields = ("nome", "nif", "email")


# Campo `idade` é calculado/mantido na BD, pelo que fica apenas de leitura no Admin.
@admin.register(Paciente)
class PacienteAdmin(admin.ModelAdmin):
    list_display = ("id_paciente", "nome", "data_nascimento", "idade", "genero", "contato")
    search_fields = ("nome", "contato")
    readonly_fields = ("idade",)


@admin.register(TipoTrabalho)
class TipoTrabalhoAdmin(admin.ModelAdmin):
    list_display = ("id_tipo_trabalho", "designacao")
    search_fields = ("designacao",)


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ("id_material", "designacao", "unidade_medida", "lote")
    search_fields = ("designacao", "lote")


@admin.register(Cor)
class CorAdmin(admin.ModelAdmin):
    list_display = ("id_cor", "codigo", "designacao", "escala")
    search_fields = ("codigo", "designacao", "escala")


@admin.register(Dente)
class DenteAdmin(admin.ModelAdmin):
    list_display = ("id_dente", "numero_fdi", "designacao")
    search_fields = ("numero_fdi", "designacao")
    ordering = ("numero_fdi",)


@admin.register(Medico)
class MedicoAdmin(admin.ModelAdmin):
    list_display = ("id_medico", "nome", "especialidade", "clinica", "contato")
    list_filter = ("clinica",)
    search_fields = ("nome", "especialidade")


@admin.register(Encomenda)
class EncomendaAdmin(admin.ModelAdmin):
    list_display = ("id_encomenda", "estado", "medico", "paciente", "data_prevista_entrega", "data_entrega")
    list_filter = ("estado",)
    search_fields = ("observacoes", "medico__nome", "paciente__nome")


@admin.register(Trabalho)
class TrabalhoAdmin(admin.ModelAdmin):
    list_display = (
        "id_trabalho",
        "encomenda",
        "tipo_trabalho",
        "estado",
        "percentagem_conclusao",
        "aceite",
        "colaborador_atual",
    )
    list_filter = ("estado", "aceite", "tipo_trabalho")
    search_fields = ("descricao", "material")


@admin.register(GrupoDentes)
class GrupoDentesAdmin(admin.ModelAdmin):
    list_display = ("id_grupo", "designacao", "trabalho", "material", "cor")
    search_fields = ("designacao",)


@admin.register(GrupoDentesDente)
class GrupoDentesDenteAdmin(admin.ModelAdmin):
    list_display = ("id_grupo_dente", "grupo", "dente")


@admin.register(TrabalhoMaterial)
class TrabalhoMaterialAdmin(admin.ModelAdmin):
    list_display = ("id_trabalho_material", "trabalho", "material", "quantidade")


@admin.register(EtapaEncomenda)
class EtapaEncomendaAdmin(admin.ModelAdmin):
    list_display = ("id_etapa", "encomenda", "ordem", "designacao", "estado")
    list_filter = ("estado",)


@admin.register(EtapaTrabalho)
class EtapaTrabalhoAdmin(admin.ModelAdmin):
    list_display = ("id_etapa", "trabalho", "ordem", "designacao", "estado", "colaborador")
    list_filter = ("estado",)


@admin.register(Ficheiro)
class FicheiroAdmin(admin.ModelAdmin):
    list_display = ("id_ficheiro", "nome", "formato", "trabalho")
    search_fields = ("nome",)


@admin.register(Fotografia)
class FotografiaAdmin(admin.ModelAdmin):
    list_display = ("id_fotografia", "trabalho", "caminho", "data_upload")


# Registo de auditoria imutável: bloqueia criação, edição e eliminação manual no Admin para garantir rastreabilidade.
@admin.register(HistoricoAlteracao)
class HistoricoAlteracaoAdmin(admin.ModelAdmin):
    list_display = ("id_alteracao", "encomenda", "tipo_alteracao", "utilizador_responsavel", "data_alteracao")
    list_filter = ("tipo_alteracao",)
    readonly_fields = ("data_alteracao", "tipo_alteracao", "descricao", "utilizador_responsavel", "encomenda")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PerfilUtilizador)
class PerfilUtilizadorAdmin(admin.ModelAdmin):
    list_display = ("id_perfil", "user", "tipo_utilizador", "is_rececionista", "clinica", "medico")
    list_filter = ("tipo_utilizador", "is_rececionista")
    search_fields = ("user__username", "user__email")


@admin.register(NotaTrabalho)
class NotaTrabalhoAdmin(admin.ModelAdmin):
    list_display = ("id_nota", "trabalho", "autor", "visivel_cliente", "data_criacao")
    list_filter = ("visivel_cliente",)


@admin.register(Notificacao)
class NotificacaoAdmin(admin.ModelAdmin):
    list_display = ("id_notificacao", "user", "trabalho", "lida", "data_criacao")
    list_filter = ("lida",)


@admin.register(ClinicaConfigPortal)
class ClinicaConfigPortalAdmin(admin.ModelAdmin):
    list_display = ("clinica", "ativa", "validada", "faturacao")
    list_filter = ("ativa", "validada")


# Credenciais de acesso rápido por número da Ordem dos Médicos Dentistas (OMD) e PIN.
@admin.register(MedicoAcessoOmd)
class MedicoAcessoOmdAdmin(admin.ModelAdmin):
    list_display = ("id_acesso", "medico", "numero_ordem", "ativo")
    list_filter = ("ativo",)
    search_fields = ("numero_ordem", "medico__nome")


@admin.register(SolicitacaoTrabalho)
class SolicitacaoTrabalhoAdmin(admin.ModelAdmin):
    list_display = ("id_solicitacao", "trabalho", "medico", "tipo", "estado", "data_criacao")
    list_filter = ("tipo", "estado")


@admin.register(MensagemPortal)
class MensagemPortalAdmin(admin.ModelAdmin):
    list_display = ("id_mensagem", "autor_nome", "clinica", "trabalho", "data_criacao")
    search_fields = ("autor_nome", "texto")


@admin.register(ContactoPublico)
class ContactoPublicoAdmin(admin.ModelAdmin):
    list_display = ("id_contacto", "nome", "email", "assunto", "data_criacao")
    search_fields = ("nome", "email", "assunto")


@admin.register(NewsletterSubscricao)
class NewsletterSubscricaoAdmin(admin.ModelAdmin):
    list_display = ("id_subscricao", "email", "consentimento", "data_criacao")
    search_fields = ("email",)


@admin.register(CodigoRecuperacaoPassword)
class CodigoRecuperacaoPasswordAdmin(admin.ModelAdmin):
    list_display = ("id_codigo", "user", "usado", "expira_em", "data_criacao")
    list_filter = ("usado",)
