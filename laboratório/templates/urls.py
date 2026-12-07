"""
O que é: Roteamento de URLs da interface web clássica (`laboratorio`) servida com templates Django.
Para a defesa: Liga os caminhos HTML do site público, painéis (admin, colaborador, cliente), encomendas, trabalhos e anexos às respetivas views.
"""

from django.urls import path
from . import views as v

urlpatterns = [
    path("", v.website, name="home"),
    path("website/", v.website, name="website"),
    path("trabalhos/", v.trabalho_list, name="trabalho_list"),
    path("catalogo-stock/", v.catalogo_stock, name="catalogo_stock"),
    path("ficheiros-stl/", v.ficheiros_stl, name="ficheiros_stl"),
    path("notificacoes/", v.notificacoes, name="notificacoes"),
    path("solicitacoes/", v.solicitacoes, name="solicitacoes"),
    path("mensagens/", v.mensagens, name="mensagens"),
    path("login/", v.login_view, name="login"),
    path("logout/", v.logout_view, name="logout"),
    path("painel/", v.dashboard, name="dashboard"),
    path("painel/colaborador/", v.dashboard_colaborador, name="dashboard_colaborador"),
    path("painel/cliente/", v.dashboard_cliente, name="dashboard_cliente"),

    path("utilizadores/", v.utilizador_list, name="utilizador_list"),
    path("utilizadores/novo/", v.utilizador_create, name="utilizador_novo"),
    path("materiais/", v.MaterialList.as_view(), name="material_list"),
    path("materiais/novo/", v.MaterialCreate.as_view(), name="material_novo"),

    path("trabalhos/<int:pk>/aceitar/", v.trabalho_aceitar, name="trabalho_aceitar"),
    path("trabalhos/<int:pk>/assumir/", v.trabalho_assumir, name="trabalho_assumir"),
    path("trabalhos/<int:pk>/finalizar-etapa/", v.trabalho_finalizar_etapa, name="trabalho_finalizar_etapa"),
    path("trabalhos/<int:pk>/notas/", v.nota_create, name="nota_create"),
    path("notas/<int:pk>/apagar/", v.nota_delete, name="nota_delete"),
    path("cliente/pedido/novo/", v.cliente_pedido_create, name="cliente_pedido_novo"),
    path("notificacoes/<int:pk>/ler/", v.notificacao_ler, name="notificacao_ler"),

    path("clinicas/", v.ClinicaList.as_view(), name="clinica_list"),
    path("clinicas/nova/", v.ClinicaCreate.as_view(), name="clinica_nova"),
    path("medicos/", v.MedicoList.as_view(), name="medico_list"),
    path("medicos/novo/", v.MedicoCreate.as_view(), name="medico_novo"),
    path("pacientes/", v.PacienteList.as_view(), name="paciente_list"),
    path("pacientes/novo/", v.PacienteCreate.as_view(), name="paciente_novo"),

    path("encomendas/", v.encomenda_list, name="encomenda_list"),
    path("encomendas/nova/", v.encomenda_create, name="encomenda_nova"),
    path("encomendas/<int:pk>/", v.encomenda_detail, name="encomenda_detail"),
    path("encomendas/<int:pk>/editar/", v.encomenda_update, name="encomenda_editar"),
    path("encomendas/<int:pk>/cancelar/", v.encomenda_cancelar, name="encomenda_cancelar"),
    path("encomendas/<int:pk>/apagar/", v.encomenda_apagar, name="encomenda_apagar"),
    path("encomendas/<int:pk>/trabalhos/novo/", v.trabalho_create, name="trabalho_novo"),

    path("trabalhos/<int:pk>/", v.trabalho_detail, name="trabalho_detail"),
    path("trabalhos/<int:pk>/avancar/", v.trabalho_avancar, name="trabalho_avancar"),
    path("trabalhos/<int:pk>/grupos/", v.grupo_create, name="grupo_novo"),
    path("trabalhos/<int:pk>/materiais/", v.material_add, name="material_add"),
    path("trabalhos/<int:pk>/ficheiros/", v.ficheiro_upload, name="ficheiro_upload"),
    path("trabalhos/<int:pk>/fotografias/", v.fotografia_upload, name="fotografia_upload"),
]
