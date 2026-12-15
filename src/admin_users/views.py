"""admin_users 域 views —— 1 op；service 组装 dict、serializer_class=None
（T4 controller 豁免 idiom）。平台级面：默认 BearerAuthentication +
IsAuthenticated（settings 默认），无 token → 401。
"""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from admin_users.service import AdminUsersService
from infra.pagination import page_params

_service = AdminUsersService()


class AdminUsersView(APIView):
    """GET /api/v1/admin/users —— Page<SysUser>（全平台用户模糊搜索）。"""

    serializer_class = None

    def get(self, request: Request) -> Response:
        query = (request.query_params.get("query") or "").strip()
        page, page_size = page_params(request)
        return Response(_service.list_users(query, page, page_size))
