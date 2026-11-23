from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import (
    ClinicViewSet, DoctorViewSet, EmployeeViewSet, GroupViewSet, StageViewSet,
    WorkTypeViewSet, WorkRequestViewSet, WorkViewSet, MaterialViewSet,
    RequestViewSet, NotificationViewSet, NoteViewSet, MessageViewSet,
    StlFileViewSet, login_view, logout_view, current_user_view, omd_login_view,
    bootstrap_view, dashboard_view,
    public_contact_view, public_newsletter_view,
    password_reset_request_view, password_reset_confirm_view,
)

router = DefaultRouter()
router.register("clinicas", ClinicViewSet)
router.register("medicos", DoctorViewSet)
router.register("colaboradores", EmployeeViewSet)
router.register("grupos", GroupViewSet)
router.register("etapas", StageViewSet)
router.register("tipos", WorkTypeViewSet)
router.register("pedidos-trabalho", WorkRequestViewSet)
router.register("work-requests", WorkRequestViewSet, basename="work-request")
router.register("trabalhos", WorkViewSet)
router.register("materiais", MaterialViewSet)
router.register("solicitacoes", RequestViewSet)
router.register("notificacoes", NotificationViewSet)
router.register("notifications", NotificationViewSet, basename="notification-alias")
router.register("notas", NoteViewSet)
router.register("mensagens", MessageViewSet)
router.register("messages", MessageViewSet, basename="message-alias")
router.register("ficheiros", StlFileViewSet)
router.register("files", StlFileViewSet, basename="file-alias")

urlpatterns = [
    path("auth/login/", login_view),
    path("auth/login-omd/", omd_login_view),
    path("auth/omd-login/", omd_login_view),
    path("auth/logout/", logout_view),
    path("auth/current-user/", current_user_view),
    path("auth/me/", current_user_view),
    path("auth/password-reset/request/", password_reset_request_view),
    path("auth/password-reset/confirm/", password_reset_confirm_view),
    path("public/contact/", public_contact_view),
    path("public/newsletter/", public_newsletter_view),
    path("bootstrap/", bootstrap_view),
    path("dashboard/", dashboard_view),
    path("", include(router.urls)),
]
