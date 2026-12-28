"""
Rotas da interface web `laboratorio` (funções puras, sem ORM Class-Based Views).
"""

from django.urls import path

from . import views as v

urlpatterns = [
    path("", v.website, name="home"),
    path("website/", v.website, name="website"),
    path("login/", v.login_view, name="login"),
    path("logout/", v.logout_view, name="logout"),
    path("painel/", v.dashboard, name="dashboard"),
    path("painel/colaborador/", v.dashboard_colaborador, name="dashboard_colaborador"),
    path("painel/cliente/", v.dashboard_cliente, name="dashboard_cliente"),
    path("clinicas/", v.clinica_list, name="clinica_list"),
    path("clinicas/nova/", v.clinica_create, name="clinica_nova"),
    path("medicos/", v.medico_list, name="medico_list"),
    path("medicos/novo/", v.medico_create, name="medico_novo"),
    path("pacientes/", v.paciente_list, name="paciente_list"),
    path("pacientes/novo/", v.paciente_create, name="paciente_novo"),
    path("materiais/", v.material_list, name="material_list"),
    path("materiais/novo/", v.material_create, name="material_novo"),
    path("encomendas/", v.encomenda_list, name="encomenda_list"),
    path("encomendas/nova/", v.encomenda_create, name="encomenda_nova"),
    path("encomendas/<int:pk>/", v.encomenda_detail, name="encomenda_detail"),
    path("encomendas/<int:pk>/cancelar/", v.encomenda_cancelar, name="encomenda_cancelar"),
    path("encomendas/<int:pk>/apagar/", v.encomenda_apagar, name="encomenda_apagar"),
    path("trabalhos/", v.trabalho_list, name="trabalho_list"),
    path("trabalhos/<int:pk>/", v.trabalho_detail, name="trabalho_detail"),
    path("trabalhos/<int:pk>/avancar/", v.trabalho_avancar, name="trabalho_avancar"),
    path("trabalhos/<int:pk>/notas/", v.nota_create, name="nota_create"),
    path("utilizadores/", v.utilizador_list, name="utilizador_list"),
    path("utilizadores/novo/", v.utilizador_create, name="utilizador_novo"),
    path("catalogo-stock/", v.catalogo_stock, name="catalogo_stock"),
    path("ficheiros-stl/", v.ficheiros_stl, name="ficheiros_stl"),
    path("notificacoes/", v.notificacoes, name="notificacoes"),
    path("solicitacoes/", v.solicitacoes, name="solicitacoes"),
    path("mensagens/", v.mensagens, name="mensagens"),
]
