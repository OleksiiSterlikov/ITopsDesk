"""Internal work management API views."""

from __future__ import annotations

from datetime import date
from typing import Any, cast
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.assets.models import Asset
from apps.assets.selectors import assets_visible_to_user
from apps.locations.models import Rack, Room
from apps.organizations.models import OrganizationUnit, Team
from apps.service_desk.models import Ticket
from apps.service_desk.selectors import tickets_visible_to_user
from apps.work_management.models import WorkOrder, WorkOrderPriority, WorkType
from apps.work_management.policies import (
    can_assign_work_order,
    can_complete_work_order,
    can_create_work_order,
    can_record_work_log,
)
from apps.work_management.selectors import (
    work_order_base_queryset,
    work_orders_visible_to_user,
)
from apps.work_management.services import (
    assign_work_order,
    complete_work_order,
    create_work_order,
    record_work_log,
)


def _api_user(request: Request) -> User:
    if not isinstance(request.user, User) or not request.user.is_authenticated:
        raise PermissionDenied
    return request.user


def _validation_error_response(exc: ValidationError) -> Response:
    return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)


class WorkOrderSerializer(serializers.ModelSerializer[WorkOrder]):
    work_type = serializers.CharField(source="work_type.name")

    class Meta:
        model = WorkOrder
        fields = [
            "id",
            "public_id",
            "number",
            "title",
            "description",
            "work_type_id",
            "work_type",
            "status",
            "priority",
            "ticket_id",
            "organization_unit_id",
            "target_room_id",
            "target_rack_id",
            "created_by_id",
            "due_at",
            "started_at",
            "completed_at",
            "completed_by_id",
            "completion_summary",
            "created_at",
            "updated_at",
        ]


class WorkOrderCreateSerializer(serializers.Serializer[Any]):
    title = serializers.CharField(max_length=255)
    work_type = serializers.PrimaryKeyRelatedField(
        queryset=WorkType.objects.filter(is_active=True)
    )
    description = serializers.CharField(required=False, allow_blank=True)
    priority = serializers.ChoiceField(
        choices=WorkOrderPriority.choices,
        default=WorkOrderPriority.NORMAL,
    )
    ticket = serializers.PrimaryKeyRelatedField(
        queryset=Ticket.objects.all(),
        required=False,
        allow_null=True,
    )
    organization_unit = serializers.PrimaryKeyRelatedField(
        queryset=OrganizationUnit.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    target_room = serializers.PrimaryKeyRelatedField(
        queryset=Room.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    target_rack = serializers.PrimaryKeyRelatedField(
        queryset=Rack.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    related_assets = serializers.PrimaryKeyRelatedField(
        queryset=Asset.objects.all(),
        many=True,
        required=False,
    )
    due_at = serializers.DateTimeField(required=False, allow_null=True)
    reason = serializers.CharField(required=False, allow_blank=True)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        user = self.context.get("user")
        if isinstance(user, User):
            cast(Any, self.fields["ticket"]).queryset = tickets_visible_to_user(user)
            cast(
                Any, self.fields["related_assets"]
            ).child_relation.queryset = assets_visible_to_user(user)


class WorkOrderAssignSerializer(serializers.Serializer[Any]):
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
    reason = serializers.CharField(required=False, allow_blank=True)


class WorkLogCreateSerializer(serializers.Serializer[Any]):
    work_date = serializers.DateField(required=False, allow_null=True)
    duration_minutes = serializers.IntegerField(min_value=1)
    performed_action = serializers.CharField()
    result = serializers.CharField()
    related_assets = serializers.PrimaryKeyRelatedField(
        queryset=Asset.objects.all(),
        many=True,
        required=False,
    )
    location_room = serializers.PrimaryKeyRelatedField(
        queryset=Room.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    location_rack = serializers.PrimaryKeyRelatedField(
        queryset=Rack.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        user = self.context.get("user")
        if isinstance(user, User):
            cast(
                Any, self.fields["related_assets"]
            ).child_relation.queryset = assets_visible_to_user(user)


class WorkOrderCompleteSerializer(serializers.Serializer[Any]):
    completion_summary = serializers.CharField()
    reason = serializers.CharField(required=False, allow_blank=True)


class WorkOrderListCreateApiView(APIView):
    def get(self, request: Request) -> Response:
        user = _api_user(request)
        work_orders = work_orders_visible_to_user(user)[:100]
        return Response(WorkOrderSerializer(work_orders, many=True).data)

    def post(self, request: Request) -> Response:
        user = _api_user(request)
        serializer = WorkOrderCreateSerializer(
            data=request.data,
            context={"user": user},
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        organization_unit = cast(OrganizationUnit | None, data.get("organization_unit"))
        if not can_create_work_order(user, organization_unit=organization_unit):
            raise PermissionDenied
        try:
            work_order = create_work_order(
                actor=user,
                title=cast(str, data["title"]),
                work_type=cast(WorkType, data["work_type"]),
                description=cast(str, data.get("description", "")),
                priority=cast(str, data["priority"]),
                ticket=cast(Ticket | None, data.get("ticket")),
                organization_unit=organization_unit,
                target_room=cast(Room | None, data.get("target_room")),
                target_rack=cast(Rack | None, data.get("target_rack")),
                related_assets=cast(list[Asset], data.get("related_assets", [])),
                due_at=data.get("due_at"),
                reason=cast(str, data.get("reason", "")),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        return Response(
            WorkOrderSerializer(work_order).data,
            status=status.HTTP_201_CREATED,
        )


class WorkOrderDetailApiView(APIView):
    def get(self, request: Request, work_order_id: UUID) -> Response:
        user = _api_user(request)
        work_order = get_object_or_404(
            work_orders_visible_to_user(user),
            pk=work_order_id,
        )
        return Response(WorkOrderSerializer(work_order).data)


class WorkOrderAssignApiView(APIView):
    def post(self, request: Request, work_order_id: UUID) -> Response:
        user = _api_user(request)
        work_order = get_object_or_404(work_order_base_queryset(), pk=work_order_id)
        if not can_assign_work_order(user, work_order):
            raise PermissionDenied
        serializer = WorkOrderAssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            assign_work_order(
                actor=user,
                work_order=work_order,
                assigned_to=cast(User | None, data.get("assigned_to")),
                assigned_team=cast(Team | None, data.get("assigned_team")),
                reason=cast(str, data.get("reason", "")),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        work_order.refresh_from_db()
        return Response(WorkOrderSerializer(work_order).data)


class WorkLogCreateApiView(APIView):
    def post(self, request: Request, work_order_id: UUID) -> Response:
        user = _api_user(request)
        work_order = get_object_or_404(work_order_base_queryset(), pk=work_order_id)
        if not can_record_work_log(user, work_order=work_order):
            raise PermissionDenied
        serializer = WorkLogCreateSerializer(
            data=request.data,
            context={"user": user},
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            work_log = record_work_log(
                actor=user,
                work_order=work_order,
                work_date=cast(date | None, data.get("work_date")),
                duration_minutes=cast(int, data["duration_minutes"]),
                performed_action=cast(str, data["performed_action"]),
                result=cast(str, data["result"]),
                related_assets=cast(list[Asset], data.get("related_assets", [])),
                location_room=cast(Room | None, data.get("location_room")),
                location_rack=cast(Rack | None, data.get("location_rack")),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        return Response(
            {"id": str(work_log.pk)},
            status=status.HTTP_201_CREATED,
        )


class WorkOrderCompleteApiView(APIView):
    def post(self, request: Request, work_order_id: UUID) -> Response:
        user = _api_user(request)
        work_order = get_object_or_404(work_order_base_queryset(), pk=work_order_id)
        if not can_complete_work_order(user, work_order):
            raise PermissionDenied
        serializer = WorkOrderCompleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            work_order = complete_work_order(
                actor=user,
                work_order=work_order,
                completion_summary=cast(
                    str,
                    serializer.validated_data["completion_summary"],
                ),
                completed_at=timezone.now(),
                reason=cast(str, serializer.validated_data.get("reason", "")),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        return Response(WorkOrderSerializer(work_order).data)
