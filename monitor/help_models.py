from django.conf import settings
from django.db import models
from django.utils import timezone


class HelpRequest(models.Model):
    class Kind(models.TextChoices):
        TRAPPED = "TRAPPED", "Trapped"
        EVACUATION = "EVACUATION", "Need evacuation"
        MEDICAL = "MEDICAL", "Medical help"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        NEW = "NEW", "New"
        ACKNOWLEDGED = "ACKNOWLEDGED", "Acknowledged"
        DEPLOYED = "DEPLOYED", "Rescuers deployed"
        ARRIVED = "ARRIVED", "Rescuers arrived"
        RESOLVED = "RESOLVED", "Resolved"

    public_id = models.CharField(max_length=64, unique=True)
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.OTHER)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.NEW, db_index=True)
    resident_name = models.CharField(max_length=150, blank=True)
    phone_number = models.CharField(max_length=20, blank=True)
    message = models.TextField(blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    accuracy_m = models.FloatField(null=True, blank=True)
    location_source = models.CharField(max_length=20, blank=True)
    is_test = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    deployed_at = models.DateTimeField(null=True, blank=True)
    arrived_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="help_requests")

    class Meta:
        app_label = "monitor"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_kind_display()} {self.status} #{self.pk}"
