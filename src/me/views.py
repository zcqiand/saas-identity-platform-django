"""me 域 views —— 4 op（M01.F01.I01 whoami / M01.F03.I01 listMyTenants /
M01.F03.I02 switchTenant / M04.F04.I08 getMyMenus）。

受保护面：默认 permission IsAuthenticated + BearerAuthentication（settings
默认），无 token → 401；业务错误走 authn.errors 族（ApiError → {code,message}
信封全局注册）。
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, cast

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from me.service import MeService

if TYPE_CHECKING:
    # 短名 idiom（src 上 sys.path）；长名 saas_identity_platform_django.auth 会与
    # 短名 auth 双身份撞 mypy「Source file found twice」（仓身份包 mypy 双身份坑）
    from auth import Principal

_service = MeService()


def _principal(request: Request) -> Principal:
    """BearerAuthentication 保证 authenticated 面 request.user 即 Principal
    （settings 默认 IsAuthenticated，401 由 DRF 承接）；tenants 域
    `cast(request.user.id)` 同款边界 cast。"""
    return cast("Principal", request.user)


class WhoamiView(APIView):
    """GET /api/v1/me —— CurrentUser（memberships + currentTenantId）。"""

    # 输出形状由 service 组装（controller 书面豁免 serializers.py，round 1）
    serializer_class = None

    def get(self, request: Request) -> Response:
        return Response(_service.whoami(_principal(request)))


class MyTenantsView(APIView):
    """GET /api/v1/me/tenants —— active TenantMembership 数组。"""

    serializer_class = None

    def get(self, request: Request) -> Response:
        return Response(_service.list_my_tenants(_principal(request)))


class SwitchTenantView(APIView):
    """POST /api/v1/me/tenants/{tenantId}/switch —— 无状态签发（不写库）；输入无 body。"""

    serializer_class = None

    def post(self, request: Request, me_tenant_id: uuid.UUID) -> Response:
        return Response(_service.switch(_principal(request), me_tenant_id))


class MyMenusView(APIView):
    """GET /api/v1/me/menus —— Record<appCode, EffectiveMenuNode[]>。"""

    serializer_class = None

    def get(self, request: Request) -> Response:
        return Response(_service.menus(_principal(request)))
