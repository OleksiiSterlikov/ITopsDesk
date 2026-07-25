"""Internal software asset management API views."""

from __future__ import annotations

from datetime import date
from typing import Any, cast
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.assets.models import Asset
from apps.locations.models import Rack, Room
from apps.organizations.models import OrganizationUnit
from apps.software_assets.models import (
    InstallationLifecycleState,
    InstallationSource,
    InstallationType,
    SoftwareInstallation,
    SoftwareProduct,
    SoftwareVendor,
    SoftwareVersion,
)
from apps.software_assets.policies import (
    can_manage_installation,
    can_manage_software_catalog,
    can_view_installation,
)
from apps.software_assets.selectors import (
    installation_base_queryset,
    installations_visible_to_user,
    products_visible_to_user,
)
from apps.software_assets.services import (
    create_software_product,
    register_installation,
    remove_installation,
    verify_installation,
)


def _api_user(request: Request) -> User:
    if not isinstance(request.user, User) or not request.user.is_authenticated:
        raise PermissionDenied
    return request.user


def _validation_error_response(exc: ValidationError) -> Response:
    return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)


class ProductSerializer(serializers.ModelSerializer[SoftwareProduct]):
    vendor = serializers.CharField(source="vendor.name")

    class Meta:
        model = SoftwareProduct
        fields = [
            "id",
            "public_id",
            "vendor_id",
            "vendor",
            "name",
            "category",
            "purpose",
            "licensing_model",
            "approval_state",
            "support_status",
            "is_active",
            "created_at",
            "updated_at",
        ]


class ProductCreateSerializer(serializers.Serializer[Any]):
    vendor = serializers.PrimaryKeyRelatedField(
        queryset=SoftwareVendor.objects.filter(is_active=True)
    )
    name = serializers.CharField(max_length=255)
    category = serializers.CharField(required=False, allow_blank=True)
    purpose = serializers.CharField(required=False, allow_blank=True)
    licensing_model = serializers.CharField(required=False, allow_blank=True)
    approval_state = serializers.CharField(required=False, allow_blank=True)
    support_status = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    reason = serializers.CharField(required=False, allow_blank=True)


class InstallationSerializer(serializers.ModelSerializer[SoftwareInstallation]):
    product = serializers.CharField(source="product.name")
    version = serializers.SerializerMethodField()

    class Meta:
        model = SoftwareInstallation
        fields = [
            "id",
            "public_id",
            "product_id",
            "product",
            "version_id",
            "version",
            "target_asset_id",
            "target_user_id",
            "target_unit_id",
            "target_room_id",
            "target_rack_id",
            "installation_type",
            "source",
            "lifecycle_state",
            "license_allocation_id",
            "installed_at",
            "last_verified_at",
            "removed_at",
            "confidence",
            "verification_notes",
            "created_at",
            "updated_at",
        ]

    def get_version(self, installation: SoftwareInstallation) -> str:
        if installation.version is None:
            return ""
        return installation.version.version


class InstallationCreateSerializer(serializers.Serializer[Any]):
    product = serializers.PrimaryKeyRelatedField(
        queryset=SoftwareProduct.objects.filter(is_active=True)
    )
    version = serializers.PrimaryKeyRelatedField(
        queryset=SoftwareVersion.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    target_asset = serializers.PrimaryKeyRelatedField(
        queryset=Asset.objects.all(),
        required=False,
        allow_null=True,
    )
    target_user = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    target_unit = serializers.PrimaryKeyRelatedField(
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
    installation_type = serializers.ChoiceField(
        choices=InstallationType.choices,
        default=InstallationType.INSTALLED,
    )
    source = serializers.ChoiceField(  # type: ignore[assignment]
        choices=InstallationSource.choices,
        default=InstallationSource.MANUAL,
    )
    lifecycle_state = serializers.ChoiceField(
        choices=InstallationLifecycleState.choices,
        default=InstallationLifecycleState.INSTALLED,
    )
    installed_at = serializers.DateField(required=False, allow_null=True)
    confidence = serializers.IntegerField(min_value=0, max_value=100, default=100)
    verification_notes = serializers.CharField(required=False, allow_blank=True)
    reason = serializers.CharField(required=False, allow_blank=True)


class InstallationVerifySerializer(serializers.Serializer[Any]):
    verified_at = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class InstallationRemoveSerializer(serializers.Serializer[Any]):
    removed_at = serializers.DateField(required=False, allow_null=True)
    reason = serializers.CharField()


class ProductListCreateApiView(APIView):
    def get(self, request: Request) -> Response:
        user = _api_user(request)
        products = products_visible_to_user(user)[:100]
        return Response(ProductSerializer(products, many=True).data)

    def post(self, request: Request) -> Response:
        user = _api_user(request)
        if not can_manage_software_catalog(user):
            raise PermissionDenied
        serializer = ProductCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            product = create_software_product(
                actor=user,
                vendor=cast(SoftwareVendor, data["vendor"]),
                name=cast(str, data["name"]),
                category=cast(str, data.get("category", "")),
                purpose=cast(str, data.get("purpose", "")),
                licensing_model=cast(str, data.get("licensing_model", ""))
                or "COMMERCIAL",
                approval_state=cast(str, data.get("approval_state", "")) or "UNKNOWN",
                support_status=cast(str, data.get("support_status", "")) or "UNKNOWN",
                notes=cast(str, data.get("notes", "")),
                reason=cast(str, data.get("reason", "")),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        return Response(ProductSerializer(product).data, status=status.HTTP_201_CREATED)


class ProductDetailApiView(APIView):
    def get(self, request: Request, product_id: UUID) -> Response:
        user = _api_user(request)
        product = get_object_or_404(products_visible_to_user(user), pk=product_id)
        return Response(ProductSerializer(product).data)


class InstallationListCreateApiView(APIView):
    def get(self, request: Request) -> Response:
        user = _api_user(request)
        installations = installations_visible_to_user(user)[:100]
        return Response(InstallationSerializer(installations, many=True).data)

    def post(self, request: Request) -> Response:
        user = _api_user(request)
        if not can_manage_installation(user):
            raise PermissionDenied
        serializer = InstallationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            installation = register_installation(
                actor=user,
                product=cast(SoftwareProduct, data["product"]),
                version=cast(SoftwareVersion | None, data.get("version")),
                target_asset=cast(Asset | None, data.get("target_asset")),
                target_user=cast(User | None, data.get("target_user")),
                target_unit=cast(OrganizationUnit | None, data.get("target_unit")),
                target_room=cast(Room | None, data.get("target_room")),
                target_rack=cast(Rack | None, data.get("target_rack")),
                installation_type=cast(str, data["installation_type"]),
                source=cast(str, data["source"]),
                lifecycle_state=cast(str, data["lifecycle_state"]),
                installed_at=cast(date | None, data.get("installed_at")),
                confidence=cast(int, data["confidence"]),
                verification_notes=cast(str, data.get("verification_notes", "")),
                reason=cast(str, data.get("reason", "")),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        return Response(
            InstallationSerializer(installation).data,
            status=status.HTTP_201_CREATED,
        )


class InstallationVerifyApiView(APIView):
    def post(self, request: Request, installation_id: UUID) -> Response:
        user = _api_user(request)
        installation = get_object_or_404(
            installation_base_queryset(), pk=installation_id
        )
        if not can_view_installation(user, installation) or not can_manage_installation(
            user,
            installation,
        ):
            raise PermissionDenied
        serializer = InstallationVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            installation = verify_installation(
                actor=user,
                installation=installation,
                verified_at=cast(
                    date | None, serializer.validated_data.get("verified_at")
                ),
                notes=cast(str, serializer.validated_data.get("notes", "")),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        return Response(InstallationSerializer(installation).data)


class InstallationRemoveApiView(APIView):
    def post(self, request: Request, installation_id: UUID) -> Response:
        user = _api_user(request)
        installation = get_object_or_404(
            installation_base_queryset(), pk=installation_id
        )
        if not can_manage_installation(user, installation):
            raise PermissionDenied
        serializer = InstallationRemoveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            installation = remove_installation(
                actor=user,
                installation=installation,
                removed_at=cast(
                    date | None, serializer.validated_data.get("removed_at")
                ),
                reason=cast(str, serializer.validated_data["reason"]),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        return Response(InstallationSerializer(installation).data)
