"""authn 域 views —— POST /auth/login（M01.F04.I01）/ POST /auth/logout（M01.F04.I06）。

公开面（AllowAny，rails/go 镜像同款）：登录/登出本身不持 token。错误由
envelope_exception_handler 统一 {code,message} 信封（400/401/403）。
"""

from __future__ import annotations

from typing import cast

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from authn.errors import BadRequestError
from authn.serializers import LoginRequestSerializer
from authn.service import AuthService

_service = AuthService()


class LoginView(APIView):
    """POST /api/v1/auth/login —— 本地验密 + 本地 mint JWT（rails LoginService 镜像）。"""

    permission_classes = [AllowAny]
    serializer_class = LoginRequestSerializer

    def post(self, request: Request) -> Response:
        payload = request.data
        if not isinstance(payload, dict):
            raise BadRequestError("username, password and clientId are required")
        ser = LoginRequestSerializer(data=payload)
        if not ser.is_valid():
            raise BadRequestError("username, password and clientId are required")
        data: dict[str, object] = ser.validated_data
        body = _service.login(
            cast("str", data["username"]),
            cast("str", data["password"]),
            cast("str", data["clientId"]),
        )
        return Response(body, status=status.HTTP_200_OK)


class LogoutView(APIView):
    """POST /api/v1/auth/logout —— 家族正典恒 204（token 缺失/无效也 204）。"""

    permission_classes = [AllowAny]
    serializer_class = None

    def post(self, _request: Request) -> Response:
        # 家族正典：登出无服务端会话失效面，恒 204（token 缺失/无效也 204）
        return Response(status=status.HTTP_204_NO_CONTENT)
