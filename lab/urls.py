"""
Rotas explícitas da API REST (`lab`) sem `DefaultRouter` nem `ModelViewSet` (ABD Aula 12).
"""

from django.urls import path

from . import portal_bridge as bridge
from . import views as v

urlpatterns = [
    # Autenticação
    path("auth/login/", v.login_view),
    path("login/", v.login_view),
    path("auth/omd-login/", bridge.omd_login_view),
    path("auth/login-omd/", bridge.omd_login_view),
    path("auth/logout/", v.logout_view),
    path("logout/", v.logout_view),
    path("auth/me/", v.current_user_view),
    path("auth/current-user/", v.current_user_view),
    path("auth/register/", v.register_view),
    path("auth/password-reset/request/", bridge.password_reset_request_view),
    path("auth/password-reset/confirm/", bridge.password_reset_confirm_view),
    # Públicos
    path("public/contact/", bridge.public_contact_view),
    path("public/newsletter/", bridge.public_newsletter_view),
    # Portal & Sync (ADM Aulas 9–12)
    path("bootstrap/", bridge.portal_bootstrap_view),
    path("dashboard/", v.dashboard_view),
    path("sync/", v.sync_view),
    # Entidades (via basededados.py)
    path("clinicas/", v.clinicas_view),
    path("clinicas/<int:pk>/", v.clinica_detail_view),
    path("colaboradores/", v.colaboradores_view),
    path("medicos/", v.medicos_view),
    path("pacientes/", v.pacientes_view),
    path("materiais/", v.materiais_view),
    path("tipos-trabalho/", v.tipos_trabalho_view),
    path("cores/", v.cores_view),
    path("dentes/", v.dentes_view),
    # Encomendas e Trabalhos (Procedimentos PL/pgSQL)
    path("encomendas/", v.encomendas_view),
    path("encomendas/<int:pk>/", v.encomenda_detail_view),
    path("encomendas/<int:pk>/cancelar/", v.encomenda_cancelar_view),
    path("trabalhos/", v.trabalhos_view),
    path("trabalhos/<int:pk>/", v.trabalho_detail_view),
    path("trabalhos/<int:pk>/avancar/", v.trabalho_avancar_view),
    path("trabalhos/<int:pk>/progresso/", v.trabalho_progresso_view),
    path("trabalhos/<int:pk>/<str:acao>/", v.trabalho_acao_portal_view),
    path("etapas-trabalho/", v.etapas_trabalho_view),
    path("etapas/<int:pk>/", v.etapa_update_view),
    path("grupos-dentes/", v.grupo_dentes_create_view),
    # Pedidos, Solicitações, Mensagens, Notas, Notificações
    path("pedidos-trabalho/", bridge.pedidos_trabalho_view),
    path("work-requests/", bridge.pedidos_trabalho_view),
    path("solicitacoes/", bridge.solicitacoes_view),
    path("solicitacoes/<int:pk>/decide/", bridge.solicitacao_decide_view),
    path("mensagens/", bridge.mensagens_view),
    path("messages/", bridge.mensagens_view),
    path("notas/", v.notas_view),
    path("notificacoes/", v.notificacoes_view),
    path("notifications/", v.notificacoes_view),
    path("notificacoes/<int:pk>/mark_read/", v.notificacao_ler_view),
    path("notifications/<int:pk>/mark_read/", v.notificacao_ler_view),
    # Ficheiros STL e Fotografias Clínicas
    path("ficheiros/", v.ficheiros_view),
    path("files/", v.ficheiros_view),
    path("ficheiros/<int:pk>/download/", v.ficheiro_download_view),
    path("files/<int:pk>/download/", v.ficheiro_download_view),
    path("fotografias/", v.fotografias_view),
    # Vistas SQL PostgreSQL (ABD)
    path("vistas/encomendas-detalhe/", v.vista_encomendas_detalhe),
    path("vistas/trabalhos-producao/", v.vista_trabalhos_producao),
    path("vistas/encomendas-atrasadas/", v.vista_encomendas_atrasadas),
    path("vistas/encomendas-resumo/", v.vista_encomendas_resumo),
    path("vistas/materiais-por-trabalho/", v.vista_materiais_por_trabalho),
    path("vistas/producao-por-clinica/", v.vista_producao_por_clinica),
]
