from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, render
from django.urls import path
from django.utils.timezone import now
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Incident, Team, Update
from .tasks import broadcast


class Report(serializers.ModelSerializer):
    class Meta:
        model = Incident
        fields = [
            "id",
            "team",
            "title",
            "public_summary",
            "severity",
            "deadline",
            "phase",
            "owner",
            "escalated",
        ]
        read_only_fields = ["deadline", "phase", "owner", "escalated"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "user" in self.context:
            self.fields["team"].queryset = teams(self.context["user"])


class Change(serializers.Serializer):
    body = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    phase = serializers.ChoiceField(choices=Incident.Phase.choices, required=False)
    owner = serializers.IntegerField(required=False)


def teams(user):
    return Team.objects.filter(members=user)


def visible(user):
    return Incident.objects.filter(team__in=teams(user))


@extend_schema(request=Report, responses=Report)
@api_view(["GET", "POST"])
@transaction.atomic
def incidents(request):
    if request.method == "GET":
        return Response(Report(visible(request.user)[:100], many=True).data)
    s = Report(data=request.data, context={"user": request.user})
    s.is_valid(raise_exception=True)
    duration = {"P1": 15, "P2": 60, "P3": 240}[s.validated_data["severity"]]
    incident = s.save(deadline=now() + timedelta(minutes=duration), owner=request.user)
    Update.objects.create(
        incident=incident, author=request.user, body="Opened investigation"
    )
    broadcast(incident, True)
    return Response(s.data, 201)


@extend_schema(request=Change, responses=Report)
@api_view(["POST"])
@transaction.atomic
def update(request, pk: int):
    i = get_object_or_404(visible(request.user).select_for_update(), pk=pk)
    if i.resolved:
        raise serializers.ValidationError("Resolved incident is read-only")
    s = Change(data=request.data)
    s.is_valid(raise_exception=True)
    data = s.validated_data
    changes = []
    if "owner" in data and data["owner"] != i.owner_id:
        i.owner = get_object_or_404(i.team.members, pk=data["owner"])
        changes.append("Assigned to " + i.owner.username)
    if data.get("phase", i.phase) != i.phase:
        i.phase = data["phase"]
        changes.append("Status changed to " + i.phase)
        if i.phase == "Resolved":
            i.resolved = now()
    if data.get("body"):
        changes.append(data["body"])
    if not changes:
        raise serializers.ValidationError("Add a note or change the incident.")
    i.save()
    Update.objects.create(incident=i, author=request.user, body=" · ".join(changes))
    broadcast(i)
    return Response(Report(i).data)


@login_required
def home(request):
    items = visible(request.user).select_related("team", "owner")
    pk = request.GET.get("id", "")
    current = (
        get_object_or_404(items, pk=int(pk))
        if pk.isdigit()
        else items.filter(resolved=None).first() or items.first()
    )
    return render(
        request,
        "home.html",
        dict(
            teams=teams(request.user),
            items=items[:60],
            current=current,
            open_count=items.filter(resolved=None).count(),
            phases=Incident.Phase.values,
        ),
    )


def status(request, key):
    team = get_object_or_404(Team, status_id=key)
    return render(
        request,
        "status.html",
        dict(
            team=team,
            items=team.incident_set.filter(resolved=None).exclude(public_summary=""),
        ),
    )


routes = [
    path("api/incidents/", incidents),
    path("api/incidents/<int:pk>/updates/", update),
    path("status/<uuid:key>/", status),
]
