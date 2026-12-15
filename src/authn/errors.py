"""authn 域家族错误契约 —— ErrorResponse {code,message} 信封 + 异常→HTTP 映射。

- 登录错误映射（恒真链裁定）：saas 4xx → 401 INVALID_CREDENTIALS（不透传 saas 内部码）；
  saas 5xx/不可达 → 502 SAAS_UNAVAILABLE（REQ-2026-023 家族统一码）。
- envelope_exception_handler 注册为 DRF EXCEPTION_HANDLER：ApiError → {code,message}
  信封，其余 DRF 原生异常走默认处理（tenants 域手工信封不受影响）。
"""

from __future__ import annotations

from typing import Any

from rest_framework.response import Response
from rest_framework.views import exception_handler


class ApiError(Exception):
    status_code = 500
    code = "INTERNAL_ERROR"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class BadRequestError(ApiError):
    status_code = 400
    code = "BAD_REQUEST"


class InvalidCredentialsError(ApiError):
    status_code = 401
    code = "INVALID_CREDENTIALS"


class SaasIdpUnavailableError(ApiError):
    """saas IdP 5xx/不可达 → 502 SAAS_UNAVAILABLE（REQ-2026-023 家族统一码）。"""

    status_code = 502
    code = "SAAS_UNAVAILABLE"


def envelope_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """ApiError → {code,message} 家族信封；其余交回 DRF 默认（401 detail 等）。"""
    if isinstance(exc, ApiError):
        return Response({"code": exc.code, "message": exc.message}, status=exc.status_code)
    return exception_handler(exc, context)
