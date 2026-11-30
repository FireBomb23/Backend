"""Modelos partilhados reexportados da app principal `lab` para evitar duplicação ORM."""

from lab.models import (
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

ESTADOS_ENCOMENDA = [(x, x) for x in ("Pendente", "Em Produção", "Em Curso", "Concluída", "Cancelada")]
ESTADOS_TRABALHO = [
    (x, x)
    for x in ("Pendente", "Aguarda Aceitação", "Em Curso", "Standby", "Concluído", "Entregue", "Cancelado", "Recusado")
]

GrupoDenteDente = GrupoDentesDente

__all__ = [
    "ESTADOS_ENCOMENDA",
    "ESTADOS_TRABALHO",
    "Clinica",
    "ClinicaConfigPortal",
    "CodigoRecuperacaoPassword",
    "ContactoPublico",
    "Cor",
    "Dente",
    "Encomenda",
    "EtapaEncomenda",
    "EtapaTrabalho",
    "Ficheiro",
    "Fotografia",
    "GrupoDenteDente",
    "GrupoDentes",
    "GrupoDentesDente",
    "HistoricoAlteracao",
    "Material",
    "Medico",
    "MedicoAcessoOmd",
    "MensagemPortal",
    "NewsletterSubscricao",
    "NotaTrabalho",
    "Notificacao",
    "Paciente",
    "PerfilUtilizador",
    "SolicitacaoTrabalho",
    "TipoTrabalho",
    "Trabalho",
    "TrabalhoMaterial",
]
