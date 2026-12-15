"""authn 域家族错误契约 —— ErrorResponse {code,message} 信封 + 异常→HTTP 映射。

- 登录错误映射（本地验密，rails LoginService 镜像）：未知用户/错密码 → 401
  INVALID_CREDENTIALS 同 body（不泄露存在性）；无 active membership/tenant 停用 →
  403 FORBIDDEN；未知 clientId → 400。
- envelope_exception_handler 注册为 DRF EXCEPTION_HANDLER：ApiError → {code,message}
  信封，其余 DRF 原生异常走默认处理（tenants 域手工信封不受影响）。
"""

from __future__ import annotations

from typing import Any  # DRF exception_handler context 契约形状（stub 契约面 Any）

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


class AccessDeniedError(ApiError):
    """无 active membership / tenant 停用 → 403 FORBIDDEN（rails AccessDenied 镜像）。"""

    status_code = 403
    code = "FORBIDDEN"


class ConflictError(ApiError):
    """唯一约束冲突 → 409 CONFLICT（tenants create / admin clients create 同族信封）。"""

    status_code = 409
    code = "CONFLICT"


class NotFoundError(ApiError):
    """资源缺失 → 404 NOT_FOUND（nextjs oracle {code: NOT_FOUND} 信封镜像；
    me 域消费：/me 用户不存在、switch 非成员/不存在 tenant）。"""

    status_code = 404
    code = "NOT_FOUND"


def envelope_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """ApiError → {code,message} 家族信封；其余交回 DRF 默认（401 detail 等）。"""
    if isinstance(exc, ApiError):
        return Response({"code": exc.code, "message": exc.message}, status=exc.status_code)
    return exception_handler(exc, context)
