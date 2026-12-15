"""AuthService —— 登录业务编排（seam 调用 + 家族错误映射）。

恒真链裁定（REQ-2026-023 lab 五仓同款）：账密+clientId 原值透传 saas IdP 换真
token；saas 4xx → 401 INVALID_CREDENTIALS 不透传；5xx/不可达 → 502
SAAS_UNAVAILABLE。成功 = 契约 LoginResponse JSON 直出（nextjs 正典形状）。
"""

from __future__ import annotations

from authn.errors import InvalidCredentialsError, SaasIdpUnavailableError
from authn.saas_client import SaasIdpClient, SaasRejectedError, SaasUnavailableError
from authn.state import saas_client


class AuthService:
    """auth 域服务；测试可注 fake seam，默认走 authn.state 生产/注入态。"""

    def __init__(self, saas: SaasIdpClient | None = None) -> None:
        self._saas = saas

    def _client(self) -> SaasIdpClient:
        if self._saas is not None:
            return self._saas
        return saas_client()

    def login(self, username: str, password: str, client_id: str) -> dict[str, object]:
        """透传凭证换 token，契约 DTO JSON 化返回（exclude_none 对齐 nextjs）。"""
        try:
            result = self._client().login(username, password, client_id)
        except SaasRejectedError as exc:
            raise InvalidCredentialsError("Invalid username or password") from exc
        except SaasUnavailableError as exc:
            raise SaasIdpUnavailableError("saas identity service unavailable") from exc
        dump: dict[str, object] = result.model_dump(mode="json", exclude_none=True)
        return dump

    def logout(self) -> None:
        """登出：家族正典（nextjs）无服务端会话失效面，恒 204 由 view 承担。"""
        return None
