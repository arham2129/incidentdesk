import os

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    def handle(self, *args, **options):
        user, created = User.objects.get_or_create(username="demo")
        if created:
            user.set_password(os.environ.get("DEMO_PASSWORD", "demo-local"))
            user.save()
        from datetime import timedelta

        from django.utils.timezone import now

        from core.models import Incident, Organization, Team, Update

        org, _ = Organization.objects.get_or_create(name="Northline")
        team, _ = Team.objects.get_or_create(name="Platform", organization=org)
        peer, _ = User.objects.get_or_create(username="sana")
        team.members.add(user, peer)
        if not team.incident_set.exists():
            for k, (title, phase) in enumerate(
                [
                    ("Delayed email delivery", "Resolved"),
                    ("Search index lag", "Monitoring"),
                    ("Checkout latency in Asia", "Investigating"),
                ]
            ):
                i = Incident.objects.create(
                    team=team,
                    title=title,
                    severity=["P3", "P2", "P1"][k],
                    owner=user,
                    phase=phase,
                    deadline=now() + timedelta(minutes=[240, 60, 15][k]),
                    resolved=None if k else now(),
                    public_summary="Some payments may take longer to confirm."
                    if k == 2
                    else "",
                )
                Update.objects.create(
                    incident=i, author=user, body="Opened investigation"
                )
                if k == 2:
                    Update.objects.create(
                        incident=i,
                        author=peer,
                        body="P95 latency climbed to 2.8 seconds after the last release. Checking the connection pool.",
                    )
                    Update.objects.create(
                        incident=i,
                        author=user,
                        body="Paused the rollout. Watching payment retries before we roll back.",
                    )
