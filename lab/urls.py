"""
O que é: Roteamento de URLs da API principal (`lab`), combinando rotas REST automáticas, ponte do portal e vistas SQL.
Para a defesa: Expõe os endpoints `/api/v2/...` (e aliases em inglês/português) para gestão de encomendas, trabalhos, autenticação e consultas agregadas da BD.
"""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .portal_bridge import (
    MensagemViewSet,
    PortalWorkRequestViewSet,
    SolicitacaoViewSet,
    omd_login_view,
    password_reset_confirm_view,
    password_reset_request_view,
    portal_bootstrap_view,
    public_contact_view,
    public_newsletter_view,
)
from .views import (
    ClinicaViewSet,
    CorViewSet,
    DenteViewSet,
    EncomendaViewSet,
    EtapaEncomendaViewSet,
    EtapaTrabalhoViewSet,
    FicheiroViewSet,
    FotografiaViewSet,
    GrupoDentesViewSet,
    HistoricoAlteracaoViewSet,
    MaterialViewSet,
    MedicoViewSet,
    NotaTrabalhoViewSet,
    NotificacaoViewSet,
    PacienteViewSet,
    PerfilUtilizadorViewSet,
    TipoTrabalhoViewSet,
    TrabalhoMaterialViewSet,
    TrabalhoViewSet,
    current_user_view,
    dashboard_view,
    login_view,
    logout_view,
    register_view,
    vista_encomendas_atrasadas,
    vista_encomendas_detalhe,
    vista_encomendas_resumo,
    vista_materiais_por_trabalho,
    vista_producao_por_clinica,
    vista_trabalhos_producao,
)

router = DefaultRouter()
router.register("clinicas", ClinicaViewSet)
router.register("medicos", MedicoViewSet)
router.register("pacientes", PacienteViewSet)
router.register("tipos-trabalho", TipoTrabalhoViewSet)
router.register("materiais", MaterialViewSet)
router.register("cores", CorViewSet)
router.register("dentes", DenteViewSet)
router.register("perfis", PerfilUtilizadorViewSet)
router.register("encomendas", EncomendaViewSet)
router.register("trabalhos", TrabalhoViewSet)
router.register("grupos-dentes", GrupoDentesViewSet)
router.register("trabalhos-materiais", TrabalhoMaterialViewSet)
router.register("etapas-encomendas", EtapaEncomendaViewSet)
router.register("etapas-trabalho", EtapaTrabalhoViewSet)
router.register("ficheiros", FicheiroViewSet)
router.register("files", FicheiroViewSet, basename="file-alias")
router.register("fotografias", FotografiaViewSet)
router.register("historico", HistoricoAlteracaoViewSet)
router.register("notas", NotaTrabalhoViewSet)
router.register("notificacoes", NotificacaoViewSet)
router.register("notifications", NotificacaoViewSet, basename="notification-alias")
router.register("pedidos-trabalho", PortalWorkRequestViewSet, basename="pedidos-trabalho")
router.register("work-requests", PortalWorkRequestViewSet, basename="work-request")
router.register("solicitacoes", SolicitacaoViewSet, basename="solicitacoes")
router.register("mensagens", MensagemViewSet, basename="mensagens")
router.register("messages", MensagemViewSet, basename="message-alias")

urlpatterns = [
    path("auth/login/", login_view),
    path("auth/omd-login/", omd_login_view),
    path("auth/login-omd/", omd_login_view),
    path("auth/logout/", logout_view),
    path("auth/me/", current_user_view),
    path("auth/current-user/", current_user_view),
    path("auth/register/", register_view),
    path("auth/password-reset/request/", password_reset_request_view),
    path("auth/password-reset/confirm/", password_reset_confirm_view),
    path("public/contact/", public_contact_view),
    path("public/newsletter/", public_newsletter_view),
    path("bootstrap/", portal_bootstrap_view),
    path("dashboard/", dashboard_view),
    path("vistas/encomendas-detalhe/", vista_encomendas_detalhe),
    path("vistas/trabalhos-producao/", vista_trabalhos_producao),
    path("vistas/encomendas-atrasadas/", vista_encomendas_atrasadas),
    path("vistas/encomendas-resumo/", vista_encomendas_resumo),
    path("vistas/materiais-por-trabalho/", vista_materiais_por_trabalho),
    path("vistas/producao-por-clinica/", vista_producao_por_clinica),
    path("", include(router.urls)),
]
