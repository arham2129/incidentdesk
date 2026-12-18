import uuid

from django.contrib.auth.models import User
from django.db import models


class Organization(models.Model):
    name = models.CharField(max_length=70)

    def __str__(self):
        return self.name


class Team(models.Model):
    name = models.CharField(max_length=70)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    members = models.ManyToManyField(User)
    status_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    def __str__(self):
        return self.name


class Incident(models.Model):
    class Severity(models.TextChoices):
        HIGH = "P1"
        MEDIUM = "P2"
        LOW = "P3"

    class Phase(models.TextChoices):
        OPEN = "Investigating"
        WATCH = "Monitoring"
        CLOSED = "Resolved"

    team = models.ForeignKey(Team, on_delete=models.CASCADE)
    title = models.CharField(max_length=120)
    public_summary = models.CharField(max_length=160, blank=True)
    severity = models.CharField(max_length=2, choices=Severity)
    phase = models.CharField(max_length=16, choices=Phase, default=Phase.OPEN)
    owner = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    created = models.DateTimeField(auto_now_add=True)
    deadline = models.DateTimeField(db_index=True)
    resolved = models.DateTimeField(null=True)
    escalated = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created", "-pk"]


class Update(models.Model):
    incident = models.ForeignKey(
        Incident, related_name="updates", on_delete=models.CASCADE
    )
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    body = models.TextField(max_length=2000)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created", "pk"]
