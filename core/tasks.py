from django.core.mail import send_mail
from django.db import transaction
from django.utils.timezone import now

from .celery import app
from .live import notify
from .models import Incident, Update


@app.task(autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def email(pk):
    incident = Incident.objects.get(pk=pk)
    for member in incident.team.members.exclude(email=""):
        send_mail(
            f"Incident #{pk} needs attention",
            f"{incident.severity} · {incident.title}",
            None,
            [member.email],
        )


def broadcast(incident, mail=False):
    for user_id in incident.team.members.values_list("pk", flat=True):
        notify(user_id)
    if mail:
        transaction.on_commit(lambda: email.delay(incident.pk), robust=True)


@app.task
def maintain():
    with transaction.atomic():
        due = Incident.objects.select_for_update(skip_locked=True).filter(
            deadline__lte=now(), resolved=None, escalated=False
        )
        for incident in due:
            incident.escalated = True
            incident.severity = "P1"
            incident.save()
            Update.objects.create(
                incident=incident, body="Resolution deadline missed. Escalated to P1."
            )
            broadcast(incident, True)
