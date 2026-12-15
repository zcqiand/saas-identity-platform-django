"""me 域 views —— 4 op（M01.F01.I01 whoami / M01.F03.I01 listMyTenants /
M01.F03.I02 switchTenant / M04.F04.I08 getMyMenus）。

受保护面：默认 permission IsAuthenticated + BearerAuthentication（settings
默认），无 token → 401；业务错误走 authn.errors 族（ApiError → {code,message}
信封全局注册）。
"""

from __future__ import annotations

import uuid

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from me.service import MeService

_service = MeService()


class WhoamiView(APIView):
    """GET /api/v1/me —— CurrentUser（memberships + currentTenantId）。"""

    def get(self, request: Request) -> Response:
        return Response(_service.whoami(request.user))


class MyTenantsView(APIView):
    """GET /api/v1/me/tenants —— active TenantMembership 数组。"""

    def get(self, request: Request) -> Response:
        return Response(_service.list_my_tenants(request.user))


class SwitchTenantView(APIView):
    """POST /api/v1/me/tenants/{tenantId}/switch —— 无状态签发（不写库）。"""

    def post(self, request: Request, me_tenant_id: uuid.UUID) -> Response:
        return Response(_service.switch(request.user, me_tenant_id))


class MyMenusView(APIView):
    """GET /api/v1/me/menus —— Record<appCode, EffectiveMenuNode[]>。"""

    def get(self, request: Request) -> Response:
        return Response(_service.menus(request.user))
