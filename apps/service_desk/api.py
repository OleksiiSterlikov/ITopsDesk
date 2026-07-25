"""Internal Service Desk API views."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.locations.models import Room
from apps.organizations.models import OrganizationUnit, Team
from apps.service_desk.models import Ticket, TicketCategory, TicketPriority, TicketQueue
from apps.service_desk.policies import (
    can_assign_ticket,
    can_create_ticket,
    can_view_ticket,
    can_work_ticket,
)
from apps.service_desk.selectors import ticket_base_queryset, tickets_visible_to_user
from apps.service_desk.services import (
    add_ticket_comment,
    assign_ticket,
    change_ticket_status,
    create_ticket,
)


def _api_user(request: Request) -> User:
    if not isinstance(request.user, User) or not request.user.is_authenticated:
        raise PermissionDenied
    return request.user


def _validation_error_response(exc: ValidationError) -> Response:
    return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)


class TicketSerializer(serializers.ModelSerializer[Ticket]):
    status_code = serializers.CharField(source="status.code")
    status = serializers.CharField(source="status.name")
    priority = serializers.CharField(source="priority.name")
    requester = serializers.CharField(source="requester_display_name")

    class Meta:
        model = Ticket
        fields = [
            "id",
            "number",
            "title",
            "description",
            "requester",
            "status_code",
            "status",
            "priority",
            "queue_id",
            "assigned_to_id",
            "organization_unit_id",
            "location_room_id",
            "created_at",
            "updated_at",
            "resolution_due_at",
        ]


class TicketCreateSerializer(serializers.Serializer[Any]):
    title = serializers.CharField(max_length=255)
    description = serializers.CharField()
    category = serializers.PrimaryKeyRelatedField(
        queryset=TicketCategory.objects.filter(is_active=True)
    )
    priority = serializers.PrimaryKeyRelatedField(
        queryset=TicketPriority.objects.filter(is_active=True)
    )
    affected_user = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    queue = serializers.PrimaryKeyRelatedField(
        queryset=TicketQueue.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    organization_unit = serializers.PrimaryKeyRelatedField(
        queryset=OrganizationUnit.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    location_room = serializers.PrimaryKeyRelatedField(
        queryset=Room.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )


class TicketAssignSerializer(serializers.Serializer[Any]):
    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    assigned_team = serializers.PrimaryKeyRelatedField(
        queryset=Team.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    queue = serializers.PrimaryKeyRelatedField(
        queryset=TicketQueue.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    reason = serializers.CharField(required=False, allow_blank=True)


class TicketStatusSerializer(serializers.Serializer[Any]):
    new_status_code = serializers.CharField(max_length=40)
    reason = serializers.CharField()


class TicketCommentSerializer(serializers.Serializer[Any]):
    body = serializers.CharField()
    is_internal = serializers.BooleanField(default=False)


class TicketListCreateApiView(APIView):
    def get(self, request: Request) -> Response:
        user = _api_user(request)
        serializer = TicketSerializer(tickets_visible_to_user(user)[:100], many=True)
        return Response(serializer.data)

    def post(self, request: Request) -> Response:
        user = _api_user(request)
        if not can_create_ticket(user):
            raise PermissionDenied
        serializer = TicketCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            ticket = create_ticket(
                actor=user,
                requester=user,
                title=cast(str, data["title"]),
                description=cast(str, data["description"]),
                category=cast(TicketCategory, data["category"]),
                priority=cast(TicketPriority, data["priority"]),
                affected_user=cast(User | None, data.get("affected_user")),
                queue=cast(TicketQueue | None, data.get("queue")),
                organization_unit=cast(
                    OrganizationUnit | None,
                    data.get("organization_unit"),
                ),
                location_room=cast(Room | None, data.get("location_room")),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        return Response(TicketSerializer(ticket).data, status=status.HTTP_201_CREATED)


class TicketDetailApiView(APIView):
    def get(self, request: Request, ticket_id: UUID) -> Response:
        user = _api_user(request)
        ticket = get_object_or_404(tickets_visible_to_user(user), pk=ticket_id)
        return Response(TicketSerializer(ticket).data)


class TicketAssignApiView(APIView):
    def post(self, request: Request, ticket_id: UUID) -> Response:
        user = _api_user(request)
        ticket = get_object_or_404(ticket_base_queryset(), pk=ticket_id)
        if not can_assign_ticket(user, ticket):
            raise PermissionDenied
        serializer = TicketAssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            assign_ticket(
                actor=user,
                ticket=ticket,
                assigned_to=cast(User | None, data.get("assigned_to")),
                assigned_team=cast(Team | None, data.get("assigned_team")),
                queue=cast(TicketQueue | None, data.get("queue")),
                reason=cast(str, data.get("reason", "")),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        ticket.refresh_from_db()
        return Response(TicketSerializer(ticket).data)


class TicketStatusApiView(APIView):
    def post(self, request: Request, ticket_id: UUID) -> Response:
        user = _api_user(request)
        ticket = get_object_or_404(ticket_base_queryset(), pk=ticket_id)
        if not can_work_ticket(user, ticket):
            raise PermissionDenied
        serializer = TicketStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            ticket = change_ticket_status(
                actor=user,
                ticket=ticket,
                new_status_code=cast(str, data["new_status_code"]),
                reason=cast(str, data["reason"]),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        return Response(TicketSerializer(ticket).data)


class TicketCommentApiView(APIView):
    def post(self, request: Request, ticket_id: UUID) -> Response:
        user = _api_user(request)
        ticket = get_object_or_404(ticket_base_queryset(), pk=ticket_id)
        if not can_view_ticket(user, ticket):
            raise PermissionDenied
        serializer = TicketCommentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            comment = add_ticket_comment(
                actor=user,
                ticket=ticket,
                body=cast(str, data["body"]),
                is_internal=bool(data["is_internal"]) and can_work_ticket(user, ticket),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        return Response({"id": str(comment.pk)}, status=status.HTTP_201_CREATED)
