"""AuthService seam —— saas IdP 薄客户端接口（测试注 fake，生产 HttpSaasIdpClient）。

恒真链出站面：POST {SAAS_BASE_URL}/api/v1/auth/login（账密+clientId 原值透传），
响应解析为 shared 契约生成物 LoginResponse（suite-hard-rules §4：DTO 只认生成物）。
错误分流：saas 4xx → SaasRejectedError（上层 401 不透传）；5xx/连接失败 →
SaasUnavailableError（上层 502 SAAS_UNAVAILABLE）。

单测禁真 HTTP：测试以 fake 注入 ``authn.state`` 缝；出站面单测 monkeypatch
``authn.saas_client.httpx.request``（lab-django saas_client 同款）。
"""

from __future__ import annotations

from typing import Protocol

import httpx

from saas_identity_platform_django.contract.models import LoginResponse

_TIMEOUT_SECONDS = 10.0
_LOGIN_PATH = "/api/v1/auth/login"


class SaasRejectedError(Exception):
    """saas 4xx 拒绝（401/400/422…）——上层统一映射 401 INVALID_CREDENTIALS。"""


class SaasUnavailableError(Exception):
    """saas 5xx / 连接失败 —— 上层映射 502 SAAS_UNAVAILABLE。"""


class SaasIdpClient(Protocol):
    """saas IdP 薄客户端缝。返回 shared 契约生成物 LoginResponse。"""

    def login(self, username: str, password: str, client_id: str) -> LoginResponse:
        """账密+clientId 原值透传 saas IdP 换真 token（恒真链出站面）。"""
        ...


def _truncate(text: str, max_len: int = 200) -> str:
    if len(text) <= max_len:
        return text
    return text[:max_len] + "..."


class HttpSaasIdpClient:
    """生产实现：httpx 出站，10s 超时（lab-django SaasAuthClient 同款）。"""

    def __init__(self, base_url: str) -> None:
        self._base = base_url.rstrip("/")

    def login(self, username: str, password: str, client_id: str) -> LoginResponse:
        try:
            resp = httpx.request(
                "POST",
                self._base + _LOGIN_PATH,
                json={"username": username, "password": password, "clientId": client_id},
                timeout=_TIMEOUT_SECONDS,
            )
        except httpx.TransportError as exc:
            raise SaasUnavailableError(f"saas auth/login connect failed: {exc}") from exc
        if resp.status_code >= 400:
            detail = f"saas auth/login {resp.status_code} {_truncate(resp.text)}"
            if resp.status_code < 500:
                raise SaasRejectedError(detail)
            raise SaasUnavailableError(detail)
        return LoginResponse.model_validate(resp.json())
