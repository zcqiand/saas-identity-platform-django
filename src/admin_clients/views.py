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
from infra.pagination import page_params

_service = AdminClientsService()


def _body(request: Request) -> dict[str, object] | None:
    """非 dict JSON body（数组/字符串）→ None，service 层 400 信封守卫（T5 idiom）。"""
    data = request.data
    return data if isinstance(data, dict) else None


class AdminClientsView(APIView):
    """GET/POST /api/v1/admin/clients。"""

    serializer_class = None

    def get(self, request: Request) -> Response:
        page, page_size = page_params(request)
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
