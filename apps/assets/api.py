"""Internal asset inventory API views."""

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
from apps.assets.models import Asset, AssetCategory, AssetModel, Manufacturer
from apps.assets.policies import can_create_asset, can_manage_asset
from apps.assets.selectors import asset_base_queryset, assets_visible_to_user
from apps.assets.services import (
    assign_asset,
    change_asset_status,
    create_asset,
    move_asset,
)
from apps.locations.models import Rack, Room
from apps.organizations.models import OrganizationUnit


def _api_user(request: Request) -> User:
    if not isinstance(request.user, User) or not request.user.is_authenticated:
        raise PermissionDenied
    return request.user


def _validation_error_response(exc: ValidationError) -> Response:
    return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)


class AssetSerializer(serializers.ModelSerializer[Asset]):
    category = serializers.CharField(source="category.name")
    manufacturer = serializers.CharField(source="manufacturer.name")

    class Meta:
        model = Asset
        fields = [
            "id",
            "public_id",
            "inventory_number",
            "serial_number",
            "category",
            "manufacturer",
            "model_id",
            "lifecycle_status",
            "condition",
            "assigned_user_id",
            "responsible_person_id",
            "responsible_unit_id",
            "current_location_room_id",
            "current_location_rack_id",
            "hostname",
            "mac_address",
            "ip_address",
            "created_at",
            "updated_at",
        ]


class AssetCreateSerializer(serializers.Serializer[Any]):
    category = serializers.PrimaryKeyRelatedField(
        queryset=AssetCategory.objects.filter(is_active=True)
    )
    manufacturer = serializers.PrimaryKeyRelatedField(
        queryset=Manufacturer.objects.filter(is_active=True)
    )
    model = serializers.PrimaryKeyRelatedField(
        queryset=AssetModel.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    inventory_number = serializers.CharField(required=False, allow_blank=True)
    serial_number = serializers.CharField(required=False, allow_blank=True)
    lifecycle_status = serializers.CharField(required=False, allow_blank=True)
    condition = serializers.CharField(required=False, allow_blank=True)
    responsible_unit = serializers.PrimaryKeyRelatedField(
        queryset=OrganizationUnit.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )


class AssetAssignSerializer(serializers.Serializer[Any]):
    assigned_user = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    responsible_person = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    responsible_unit = serializers.PrimaryKeyRelatedField(
        queryset=OrganizationUnit.objects.filter(is_active=True),
        required=False,
        allow_null=True,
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
    reason = serializers.CharField(required=False, allow_blank=True)


class AssetMoveSerializer(serializers.Serializer[Any]):
    to_location_room = serializers.PrimaryKeyRelatedField(
        queryset=Room.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    to_location_rack = serializers.PrimaryKeyRelatedField(
        queryset=Rack.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    reason = serializers.CharField(required=False, allow_blank=True)


class AssetStatusSerializer(serializers.Serializer[Any]):
    new_status = serializers.CharField(max_length=40)
    reason = serializers.CharField()


class AssetListCreateApiView(APIView):
    def get(self, request: Request) -> Response:
        user = _api_user(request)
        return Response(
            AssetSerializer(assets_visible_to_user(user)[:100], many=True).data
        )

    def post(self, request: Request) -> Response:
        user = _api_user(request)
        if not can_create_asset(user):
            raise PermissionDenied
        serializer = AssetCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            asset = create_asset(
                actor=user,
                category=cast(AssetCategory, data["category"]),
                manufacturer=cast(Manufacturer, data["manufacturer"]),
                model=cast(AssetModel | None, data.get("model")),
                inventory_number=cast(str, data.get("inventory_number", "")),
                serial_number=cast(str, data.get("serial_number", "")),
                lifecycle_status=cast(str, data.get("lifecycle_status", "DRAFT"))
                or "DRAFT",
                condition=cast(str, data.get("condition", "UNKNOWN")) or "UNKNOWN",
                responsible_unit=cast(
                    OrganizationUnit | None,
                    data.get("responsible_unit"),
                ),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        return Response(AssetSerializer(asset).data, status=status.HTTP_201_CREATED)


class AssetDetailApiView(APIView):
    def get(self, request: Request, asset_id: UUID) -> Response:
        user = _api_user(request)
        asset = get_object_or_404(assets_visible_to_user(user), pk=asset_id)
        return Response(AssetSerializer(asset).data)


class AssetAssignApiView(APIView):
    def post(self, request: Request, asset_id: UUID) -> Response:
        user = _api_user(request)
        asset = get_object_or_404(asset_base_queryset(), pk=asset_id)
        if not can_manage_asset(user, asset):
            raise PermissionDenied
        serializer = AssetAssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            assign_asset(
                actor=user,
                asset=asset,
                assigned_user=cast(User | None, data.get("assigned_user")),
                responsible_person=cast(User | None, data.get("responsible_person")),
                responsible_unit=cast(
                    OrganizationUnit | None,
                    data.get("responsible_unit"),
                ),
                location_room=cast(Room | None, data.get("location_room")),
                location_rack=cast(Rack | None, data.get("location_rack")),
                reason=cast(str, data.get("reason", "")),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        asset.refresh_from_db()
        return Response(AssetSerializer(asset).data)


class AssetMoveApiView(APIView):
    def post(self, request: Request, asset_id: UUID) -> Response:
        user = _api_user(request)
        asset = get_object_or_404(asset_base_queryset(), pk=asset_id)
        if not can_manage_asset(user, asset):
            raise PermissionDenied
        serializer = AssetMoveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            move_asset(
                actor=user,
                asset=asset,
                to_location_room=cast(Room | None, data.get("to_location_room")),
                to_location_rack=cast(Rack | None, data.get("to_location_rack")),
                reason=cast(str, data.get("reason", "")),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        asset.refresh_from_db()
        return Response(AssetSerializer(asset).data)


class AssetStatusApiView(APIView):
    def post(self, request: Request, asset_id: UUID) -> Response:
        user = _api_user(request)
        asset = get_object_or_404(asset_base_queryset(), pk=asset_id)
        if not can_manage_asset(user, asset):
            raise PermissionDenied
        serializer = AssetStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            asset = change_asset_status(
                actor=user,
                asset=asset,
                new_status=cast(str, serializer.validated_data["new_status"]),
                reason=cast(str, serializer.validated_data["reason"]),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        return Response(AssetSerializer(asset).data)
