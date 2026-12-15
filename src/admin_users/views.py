"""admin_users 域 views —— 1 op；service 组装 dict、serializer_class=None
（T4 controller 豁免 idiom）。平台级面：默认 BearerAuthentication +
IsAuthenticated（settings 默认），无 token → 401。
"""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from admin_users.service import AdminUsersService

_service = AdminUsersService()


def _page_params(request: Request) -> tuple[int, int]:
    """分页 0 基缺省 0 / pageSize 缺省 20 上限 100（saas 家族 0 基语义；
    _page_params 第 5 处逐字复用，合并推迟到 T7）。"""
    try:
        page = int(request.query_params.get("page", "0"))
    except ValueError:
        page = 0
    try:
        page_size = int(request.query_params.get("pageSize", "20"))
    except ValueError:
        page_size = 0
    return max(0, page), max(1, min(page_size, 100))


class AdminUsersView(APIView):
    """GET /api/v1/admin/users —— Page<SysUser>（全平台用户模糊搜索）。"""

    serializer_class = None

    def get(self, request: Request) -> Response:
        query = (request.query_params.get("query") or "").strip()
        page, page_size = _page_params(request)
        return Response(_service.list_users(query, page, page_size))
