"""tenant_roles 域 views —— 5 op；service 组装 dict、serializer_class=None
（T4 controller 豁免 idiom，禁 serializers.py）。"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, cast

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from authn.guard import verify_path_tenant
from tenant_roles.service import TenantRolesService

if TYPE_CHECKING:
    # 短名 idiom（长名与短名 auth 双身份撞 mypy「Source file found twice」）
    from auth import Principal

_service = TenantRolesService()


def _principal(request: Request) -> Principal:
    return cast("Principal", request.user)


def _page_params(request: Request) -> tuple[int, int]:
    """分页 0 基缺省 0 / pageSize 缺省 20 上限 100（saas 家族 0 基语义）。"""
    try:
        page = int(request.query_params.get("page", "0"))
    except ValueError:
        page = 0
    try:
        page_size = int(request.query_params.get("pageSize", "20"))
    except ValueError:
        page_size = 0
    return max(0, page), max(1, min(page_size, 100))


class TenantRolesView(APIView):
    """GET/POST /api/v1/tenants/{tenantId}/roles。"""

    serializer_class = None

    def get(self, request: Request, tenant_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        page, page_size = _page_params(request)
        return Response(_service.list_roles(tenant_id, page, page_size))

    def post(self, request: Request, tenant_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        body: dict[str, object] | None = request.data if isinstance(request.data, dict) else None
        return Response(_service.create_role(tenant_id, body), status=200)


class TenantRoleDetailView(APIView):
    """GET/PATCH/DELETE /api/v1/tenants/{tenantId}/roles/{roleId}。"""

    serializer_class = None

    def get(self, request: Request, tenant_id: uuid.UUID, role_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        return Response(_service.get_role(tenant_id, role_id))

    def patch(self, request: Request, tenant_id: uuid.UUID, role_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        body: dict[str, object] | None = request.data if isinstance(request.data, dict) else None
        return Response(_service.patch_role(tenant_id, role_id, body))

    def delete(self, request: Request, tenant_id: uuid.UUID, role_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        _service.delete_role(tenant_id, role_id)
        return Response(status=204)
