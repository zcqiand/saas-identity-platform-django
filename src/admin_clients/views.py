"""admin_clients 域 views —— 6 op；service 组装 dict、serializer_class=None
（T4 controller 豁免 idiom，禁 serializers.py）。

平台级面（不 tenant-scoped）：默认 BearerAuthentication + IsAuthenticated
（settings 默认），无 token → 401（CT：dev 模式 /admin/** authenticated 即可，
rails/nextjs 同姿态「JWT 必需、无租户校验」）。业务错误走 authn.errors 族
（ApiError → {code,message} 信封全局注册）。
"""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from admin_clients.service import AdminClientsService

_service = AdminClientsService()


def _body(request: Request) -> dict[str, object] | None:
    """非 dict JSON body（数组/字符串）→ None，service 层 400 信封守卫（T5 idiom）。"""
    data = request.data
    return data if isinstance(data, dict) else None


def _page_params(request: Request) -> tuple[int, int]:
    """分页 0 基缺省 0 / pageSize 缺省 20 上限 100（saas 家族 0 基语义；
    _page_params 第 4 处逐字复用，合并推迟到 T7）。"""
    try:
        page = int(request.query_params.get("page", "0"))
    except ValueError:
        page = 0
    try:
        page_size = int(request.query_params.get("pageSize", "20"))
    except ValueError:
        page_size = 0
    return max(0, page), max(1, min(page_size, 100))


class AdminClientsView(APIView):
    """GET/POST /api/v1/admin/clients。"""

    serializer_class = None

    def get(self, request: Request) -> Response:
        page, page_size = _page_params(request)
        return Response(_service.list_clients(page, page_size))

    def post(self, request: Request) -> Response:
        return Response(_service.create_client(_body(request)), status=200)


class AdminClientDetailView(APIView):
    """GET/PATCH/DELETE /api/v1/admin/clients/{clientId}（client_id 字符串寻址）。"""

    serializer_class = None

    def get(self, _request: Request, client_id: str) -> Response:
        return Response(_service.get_client(client_id))

    def patch(self, request: Request, client_id: str) -> Response:
        return Response(_service.patch_client(client_id, _body(request)))

    def delete(self, _request: Request, client_id: str) -> Response:
        _service.delete_client(client_id)
        return Response(status=204)


class AdminClientStatusView(APIView):
    """PATCH /api/v1/admin/clients/{clientId}/status（M04.F02.I01）。"""

    serializer_class = None

    def patch(self, request: Request, client_id: str) -> Response:
        return Response(_service.set_client_status(client_id, _body(request)))
