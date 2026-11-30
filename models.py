from django.contrib.auth.models import User
from django.db import models


class UserProfile(models.Model):
    ROLE_CHOICES = [("admin", "Admin"), ("tecnico", "Técnico"), ("clinica", "Clínica")]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    display_name = models.CharField(max_length=160)
    clinic_id = models.CharField(max_length=64, blank=True, null=True)
    doctor_id = models.CharField(max_length=64, blank=True, null=True)
    permissions = models.JSONField(default=list, blank=True)


class Clinic(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    name = models.CharField(max_length=160)
    email = models.EmailField()
    address = models.CharField(max_length=240)
    nif = models.CharField(max_length=32)
    billing = models.CharField(max_length=80)
    active = models.BooleanField(default=True)
    validated = models.BooleanField(default=False)
    notifications_enabled = models.BooleanField(default=True)


class Doctor(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name="doctors")
    name = models.CharField(max_length=160)
    order_number = models.CharField(max_length=40)
    active = models.BooleanField(default=True)
    pin = models.CharField(max_length=128)
    specialty = models.CharField(max_length=160, blank=True)
    email = models.EmailField()
    phone = models.CharField(max_length=40, blank=True)


class Employee(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    name = models.CharField(max_length=160)
    email = models.EmailField()
    role = models.CharField(max_length=40)
    permissions = models.JSONField(default=list, blank=True)
    notifications_enabled = models.BooleanField(default=True)


class Group(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    name = models.CharField(max_length=120)
    order = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)


class Stage(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    name = models.CharField(max_length=160)
    color = models.CharField(max_length=16)
    order = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)


class WorkType(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="types")
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    stage_ids = models.JSONField(default=list, blank=True)
    active = models.BooleanField(default=True)


class WorkRequest(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    reference = models.CharField(max_length=80, unique=True)
    clinic = models.ForeignKey(Clinic, on_delete=models.PROTECT, related_name="work_requests")
    doctor = models.ForeignKey(Doctor, on_delete=models.PROTECT, related_name="work_requests")
    patient = models.CharField(max_length=160)
    status = models.CharField(max_length=40, default="em_avaliacao")
    deadline = models.DateTimeField()
    next_appointment = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(blank=True, null=True)
    accepted_by = models.CharField(max_length=64, blank=True, null=True)


class Work(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    work_request = models.ForeignKey(WorkRequest, on_delete=models.CASCADE, related_name="works")
    reference = models.CharField(max_length=80)
    work_type = models.ForeignKey(WorkType, on_delete=models.PROTECT, related_name="works")
    status = models.CharField(max_length=40, default="por_iniciar")
    current_stage_id = models.CharField(max_length=64)
    stage_records = models.JSONField(default=list, blank=True)
    teeth = models.JSONField(default=list, blank=True)
    clinic_material = models.BooleanField(default=False)
    material_ids = models.JSONField(default=list, blank=True)
    material = models.CharField(max_length=160, blank=True, default="")
    assigned_to = models.CharField(max_length=64, blank=True, null=True)
    waiting_reason = models.TextField(blank=True, null=True)
    status_before_waiting = models.CharField(max_length=40, blank=True, null=True)
    waits = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(blank=True, null=True)


class Material(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    name = models.CharField(max_length=160)
    unit = models.CharField(max_length=40)
    stock = models.IntegerField(default=0)
    minimum_stock = models.IntegerField(default=0)
    batch = models.CharField(max_length=80)


class Request(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    work = models.ForeignKey(Work, on_delete=models.CASCADE, related_name="requests")
    type = models.CharField(max_length=40)
    status = models.CharField(max_length=40, default="pendente")
    reason = models.TextField()
    doctor = models.ForeignKey(Doctor, on_delete=models.PROTECT)
    consent_at = models.DateTimeField()
    consent_version = models.CharField(max_length=40)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.CharField(max_length=64, blank=True, null=True)


class Notification(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    recipient_id = models.CharField(max_length=64)
    title = models.CharField(max_length=160)
    message = models.TextField()
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    work = models.ForeignKey(Work, on_delete=models.SET_NULL, null=True, blank=True)
    work_request = models.ForeignKey(WorkRequest, on_delete=models.SET_NULL, null=True, blank=True)


class Note(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    work = models.ForeignKey(Work, on_delete=models.CASCADE, related_name="notes")
    author_id = models.CharField(max_length=64)
    content = models.TextField()
    visible_to_clinic = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Message(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    author_id = models.CharField(max_length=64)
    author_name = models.CharField(max_length=160)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    work = models.ForeignKey(Work, on_delete=models.SET_NULL, null=True, blank=True)


class StlFile(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    name = models.CharField(max_length=255)
    work = models.ForeignKey(Work, on_delete=models.CASCADE, related_name="stl_files")
    file = models.FileField(upload_to="stl/%Y/%m/")
    size_kb = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class ContactInquiry(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    name = models.CharField(max_length=160)
    email = models.EmailField()
    subject = models.CharField(max_length=120, default="Outro")
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)


class NewsletterSubscription(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    email = models.EmailField(unique=True)
    consent = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)


class PasswordResetCode(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="password_reset_codes")
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
