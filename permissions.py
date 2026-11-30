from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import Employee


def get_profile(user):
    if not user or not user.is_authenticated:
        return None
    return getattr(user, "profile", None)


def is_lab_user(user):
    profile = get_profile(user)
    return profile is not None and profile.role in {"admin", "tecnico"}


def is_admin_user(user):
    profile = get_profile(user)
    return profile is not None and profile.role == "admin"


def is_clinic_user(user):
    profile = get_profile(user)
    return profile is not None and profile.role == "clinica" and bool(profile.clinic_id)


def resolve_actor_id(user):
    profile = get_profile(user)
    if is_clinic_user(user):
        return profile.clinic_id
    if is_lab_user(user):
        if getattr(user, "email", ""):
            emp_id = Employee.objects.filter(email__iexact=user.email).values_list("id", flat=True).first()
            if emp_id:
                return emp_id
    return str(user.id) if user and user.is_authenticated else ""


def recipient_ids_for_user(user):
    profile = get_profile(user)
    if not user or not user.is_authenticated:
        return []
    candidates = [
        str(user.id),
        resolve_actor_id(user),
        getattr(profile, "clinic_id", None),
        getattr(profile, "doctor_id", None),
        getattr(profile, "display_name", None),
    ]
    seen = []
    for item in candidates:
        if item and item not in seen:
            seen.append(item)
    return seen


class IsLabUser(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and is_lab_user(request.user))


class IsAdminUser(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and is_admin_user(request.user))


class IsLabOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return is_lab_user(request.user)
