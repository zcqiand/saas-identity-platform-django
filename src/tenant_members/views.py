"""tenant_members domain views, 7 ops; service assembles dicts, serializer_class=None."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, cast

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from authn.guard import verify_path_tenant
from tenant_members.service import TenantMembersService

if TYPE_CHECKING:
    from auth import Principal

_service = TenantMembersService()


def _principal(request: Request) -> Principal:
    return cast("Principal", request.user)


def _page_params(request: Request) -> tuple[int, int]:
    try:
        page = int(request.query_params.get("page", "0"))
    except ValueError:
        page = 0
    try:
        page_size = int(request.query_params.get("pageSize", "20"))
    except ValueError:
        page_size = 0
    return max(0, page), max(1, min(page_size, 100))


class TenantMembersView(APIView):
    """GET/POST /api/v1/tenants/{tenantId}/members."""

    serializer_class = None

    def get(self, request: Request, tenant_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        page, page_size = _page_params(request)
        status_filter = request.query_params.get("status")
        return Response(_service.list_users(tenant_id, page, page_size, status_filter))

    def post(self, request: Request, tenant_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        body: dict[str, object] | None = request.data if isinstance(request.data, dict) else None
        payload, status_code = _service.create_user(tenant_id, body)
        return Response(payload, status=status_code)


class TenantMemberDetailView(APIView):
    """GET/PATCH/DELETE /api/v1/tenants/{tenantId}/members/{userId}."""

    serializer_class = None

    def get(self, request: Request, tenant_id: uuid.UUID, user_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        return Response(_service.get_user(tenant_id, user_id))

    def patch(self, request: Request, tenant_id: uuid.UUID, user_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        body: dict[str, object] | None = request.data if isinstance(request.data, dict) else None
        return Response(_service.patch_user(tenant_id, user_id, body))

    def delete(self, request: Request, tenant_id: uuid.UUID, user_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        _service.delete_user(tenant_id, user_id)
        return Response(status=204)


class TenantMemberStatusView(APIView):
    """PATCH /api/v1/tenants/{tenantId}/members/{userId}/status."""

    serializer_class = None

    def patch(self, request: Request, tenant_id: uuid.UUID, user_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        body: dict[str, object] | None = request.data if isinstance(request.data, dict) else None
        return Response(_service.change_status(tenant_id, user_id, body))


class TenantMemberRolesView(APIView):
    """PUT /api/v1/tenants/{tenantId}/members/{userId}/roles."""

    serializer_class = None

    def put(self, request: Request, tenant_id: uuid.UUID, user_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        body: dict[str, object] | None = request.data if isinstance(request.data, dict) else None
        return Response(_service.assign_roles(tenant_id, user_id, body))
