"""tenant_role_menus 域 views —— 3 op；service 组装 dict、serializer_class=None
（T4 controller 豁免 idiom）。"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, cast

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from authn.guard import verify_path_tenant
from tenant_role_menus.service import TenantRoleMenusService

if TYPE_CHECKING:
    # 短名 idiom（长名与短名 auth 双身份撞 mypy「Source file found twice」）
    from auth import Principal

_service = TenantRoleMenusService()


def _principal(request: Request) -> Principal:
    return cast("Principal", request.user)


class TenantRoleMenusView(APIView):
    """GET/PUT/DELETE /api/v1/tenants/{tenantId}/roles/{roleId}/menus。"""

    serializer_class = None

    def get(self, request: Request, tenant_id: uuid.UUID, role_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        return Response(_service.get_grant(tenant_id, role_id))

    def put(self, request: Request, tenant_id: uuid.UUID, role_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        body: dict[str, object] | None = request.data if isinstance(request.data, dict) else None
        return Response(_service.put_grant(tenant_id, role_id, body))

    def delete(self, request: Request, tenant_id: uuid.UUID, role_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        _service.delete_grant(role_id)
        return Response(status=204)
