import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


@pytest.fixture
def api():
    call_command("seed")
    c = APIClient()
    c.force_login(User.objects.get(username="demo"))
    return c


def test_dashboard(api):
    assert api.get("/").status_code == 200
    api.logout()
    assert api.get("/").status_code == 302


def test_token(api):
    api.logout()
    r = api.post("/api/token/", dict(username="demo", password="demo-local"))
    assert r.status_code == 200
    api.credentials(HTTP_AUTHORIZATION="Bearer " + r.data["access"])
    assert api.get(ENDPOINT).status_code == 200


def test_private():
    assert APIClient().get(ENDPOINT).status_code == 401


from django.utils.timezone import now

from .models import Incident, Team
from .tasks import email, maintain

ENDPOINT = "/api/incidents/"


@pytest.fixture
def issue(api):
    return Incident.objects.get(severity="P1", resolved=None)


def test_public(api, issue):
    api.logout()
    page = api.get(f"/status/{issue.team.status_id}/").content.decode()
    assert (
        issue.public_summary in page
        and issue.title not in page
        and "connection pool" not in page
    )


def test_isolation(api, issue):
    api.force_login(User.objects.create(username="outsider"))
    assert api.get(ENDPOINT).data == []
    assert (
        api.post(
            ENDPOINT, dict(team=issue.team_id, title="x", severity="P1")
        ).status_code
        == 400
    )
    assert api.post(f"{ENDPOINT}{issue.pk}/updates/", dict(body="x")).status_code == 404


def test_assignment(api, issue):
    user = User.objects.create(username="outsider")
    assert (
        api.post(f"{ENDPOINT}{issue.pk}/updates/", dict(owner=user.pk)).status_code
        == 404
    )


def test_resolve(api, issue):
    url = f"{ENDPOINT}{issue.pk}/updates/"
    assert api.post(url, dict(phase="Resolved", body="fixed")).status_code == 200
    assert api.post(url, dict(body="late")).status_code == 400
    assert (
        not api.get(f"/status/{issue.team.status_id}/")
        .content.decode()
        .count(issue.public_summary)
    )


def test_escalate(issue):
    issue.deadline = now()
    issue.severity = "P3"
    issue.save()
    maintain()
    maintain()
    issue.refresh_from_db()
    assert issue.severity == "P1" and issue.escalated
    assert issue.updates.filter(body__contains="Escalated").count() == 1


def test_email(issue, mailoutbox):
    User.objects.filter(username="demo").update(email="demo@example.org")
    email(issue.pk)
    assert len(mailoutbox) == 1


@pytest.mark.parametrize("severity", ["P1", "P2", "P3"])
def test_create(api, severity):
    r = api.post(
        ENDPOINT, dict(title="Down", team=Team.objects.first().id, severity=severity)
    )
    assert r.status_code == 201 and r.data["severity"] == severity


def test_socket(api):
    from asgiref.sync import async_to_sync
    from channels.layers import get_channel_layer
    from channels.testing import WebsocketCommunicator
    from django.contrib.auth.models import AnonymousUser

    from .live import Updates

    user = User.objects.get(username="demo")

    async def run():
        for actor in (AnonymousUser(), user):
            ws = WebsocketCommunicator(Updates.as_asgi(), "/ws/")
            ws.scope["user"] = actor
            assert (await ws.connect())[0] == actor.is_authenticated
            if actor.is_authenticated:
                await get_channel_layer().group_send(
                    "user." + str(user.id), {"type": "changed"}
                )
                assert await ws.receive_json_from() == {"refresh": True}
            await ws.disconnect()

    async_to_sync(run)()
