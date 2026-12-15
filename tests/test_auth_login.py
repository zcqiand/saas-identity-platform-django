"""auth 域 2 op（M01.F04.I01 login / I06 logout）+ AuthService seam 单测（切片批 T2）。

契约 SSOT：shared emit openapi（contract DTO 区 = 形状真源）+ CT tests/auth.test.ts
断言（黑盒仲裁）：
- login 正确凭证 200 + LoginResponse 必填字段齐全（tokenType=Bearer / expiresIn=3600 /
  availableTenants 行 = TenantMembership 六键）；
- 错密码 401 全等（family 约定）；登出 200/204 成功态。
家族语义（恒真链，REQ-2026-023 lab 五仓同款裁定）：dev 密码登录内部代理 saas IdP
（saas-nextjs）换 token；错误映射 saas 4xx → 401 不透传 / 5xx·不可达 → 502
SAAS_UNAVAILABLE。单测以 fake seam 注入 authn.state，禁真 HTTP。
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

LOGIN_URL = "/api/v1/auth/login"
LOGOUT_URL = "/api/v1/auth/logout"
SEED_USER = {"username": "alice", "password": "dev123456", "clientId": "lab-management"}

ALICE_ID = "00000000-0000-0000-0000-b00000000001"
ACME_ID = "00000000-0000-0000-0000-000000000001"

# saas IdP（nextjs 正典）LoginResponse 形状 —— fake seam 返回它，钉「真 token 直通非 noop」。
SAAS_LOGIN_PAYLOAD: dict[str, Any] = {
    "user": {
        "id": ALICE_ID,
        "username": "alice",
        "email": "alice@saas.dev",  # email-validator 拒 special-use 域（.local/.example）
        "status": "active",
        "createdAt": "2026-01-20T16:00:00+08:00",
        "updatedAt": "2026-01-20T16:00:00+08:00",
    },
    "availableTenants": [
        {
            "id": "00000000-0000-0000-0000-c00000000001",
            "userId": ALICE_ID,
            "tenantId": ACME_ID,
            "roleIds": ["00000000-0000-0000-0000-a00000000001"],
            "status": "active",
            "joinedAt": "2026-01-20T16:00:00+08:00",
        }
    ],
    "userId": ALICE_ID,
    "currentTenantId": ACME_ID,
    "accessToken": "saas-access-token-1",
    "refreshToken": "saas-refresh-token-1",
    "tokenType": "Bearer",
    "expiresIn": 3600,
    "clientId": "lab-management",
}


class FakeSaasIdp:
    """HttpSaasIdpClient 替身（SaasIdpClient Protocol 同形）：可注错、记录出站调用。"""

    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []
        self.failure: Exception | None = None

    def login(self, username: str, password: str, client_id: str) -> Any:
        from saas_identity_platform_django.contract.models import LoginResponse

        self.calls.append({"username": username, "password": password, "clientId": client_id})
        if self.failure is not None:
            raise self.failure
        return LoginResponse.model_validate(SAAS_LOGIN_PAYLOAD)


@pytest.fixture()
def fake_saas() -> FakeSaasIdp:
    return FakeSaasIdp()


@pytest.fixture()
def api(fake_saas: FakeSaasIdp) -> APIClient:
    """fake seam 挂缝（authn.state）+ APIClient。登录/登出不触 DB，无需 django_db。"""
    from authn.state import reset_saas_client, set_saas_client

    set_saas_client(fake_saas)
    yield APIClient()
    reset_saas_client()


# ---------- M01.F04.I01 POST /auth/login ----------


@pytest.mark.fn("M01.F04.I01")
def test_login_200_full_contract_shape(api: APIClient) -> None:
    resp = api.post(LOGIN_URL, SEED_USER, format="json")
    assert resp.status_code == 200, resp.content
    body = resp.json()
    # CT I22：SSOT LoginResponse 必填字段齐全
    for key in (
        "accessToken",
        "refreshToken",
        "tokenType",
        "expiresIn",
        "userId",
        "currentTenantId",
    ):
        assert body.get(key) is not None, f"login 响应缺 {key}"
    assert body["tokenType"] == "Bearer"
    assert body["expiresIn"] == 3600
    assert body["userId"] == ALICE_ID
    assert body["currentTenantId"] == ACME_ID
    assert body["clientId"] == "lab-management"
    assert isinstance(body["availableTenants"], list) and body["availableTenants"]
    # availableTenants 行 = TenantMembership（ADR-0032 扁平六键）
    for key in ("id", "userId", "tenantId", "roleIds", "status", "joinedAt"):
        assert body["availableTenants"][0].get(key) is not None, f"availableTenants 行缺 {key}"
    # 恒真链：accessToken = saas 换来的真 token（非 noop 假 token）
    assert body["accessToken"] == "saas-access-token-1"


@pytest.mark.fn("M01.F04.I01")
def test_login_passthrough_credentials_and_client_id(
    api: APIClient, fake_saas: FakeSaasIdp
) -> None:
    assert api.post(LOGIN_URL, SEED_USER, format="json").status_code == 200
    assert fake_saas.calls == [
        {"username": "alice", "password": "dev123456", "clientId": "lab-management"}
    ]


@pytest.mark.fn("M01.F04.I01")
def test_login_wrong_password_401_not_passthrough(api: APIClient, fake_saas: FakeSaasIdp) -> None:
    """saas 4xx → 401 INVALID_CREDENTIALS，不透传 saas 内部错误码。"""
    from authn.saas_client import SaasRejectedError

    fake_saas.failure = SaasRejectedError('saas auth/login 401 {"error":"invalid_credentials"}')
    resp = api.post(LOGIN_URL, {**SEED_USER, "password": "wrong-password"}, format="json")
    assert resp.status_code == 401
    body = resp.json()
    assert body["code"] == "INVALID_CREDENTIALS"
    assert "invalid_credentials" not in body["message"]  # saas 内部串不透传


@pytest.mark.fn("M01.F04.I01")
def test_login_saas_5xx_502_saas_unavailable(api: APIClient, fake_saas: FakeSaasIdp) -> None:
    from authn.saas_client import SaasUnavailableError

    fake_saas.failure = SaasUnavailableError("saas auth/login 5xx: 503")
    resp = api.post(LOGIN_URL, SEED_USER, format="json")
    assert resp.status_code == 502
    assert resp.json()["code"] == "SAAS_UNAVAILABLE"


@pytest.mark.fn("M01.F04.I01")
def test_login_missing_field_400(api: APIClient) -> None:
    resp = api.post(LOGIN_URL, {"username": "alice"}, format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


# ---------- M01.F04.I06 POST /auth/logout ----------


@pytest.mark.fn("M01.F04.I06")
def test_logout_204_no_content(api: APIClient) -> None:
    resp = api.post(LOGOUT_URL, HTTP_AUTHORIZATION="Bearer some-token")
    assert resp.status_code == 204
    assert resp.content == b""


@pytest.mark.fn("M01.F04.I06")
def test_logout_without_or_invalid_token_still_204(api: APIClient) -> None:
    # nextjs 正典：即便 token 缺失/无效也 204（不泄露 token 状态信息）
    assert api.post(LOGOUT_URL).status_code == 204
    assert api.post(LOGOUT_URL, HTTP_AUTHORIZATION="Bearer not-a-jwt").status_code == 204


# ---------- HttpSaasIdpClient 出站面（真 HTTP 客户端，transport monkeypatch 不真连） ----------


class _FakeResp:
    def __init__(self, status_code: int, payload: Any) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> Any:
        return self._payload

    @property
    def text(self) -> str:
        return str(self._payload)


@pytest.mark.fn("M01.F04.I01")
def test_saas_client_outbound_login_body_and_parse(monkeypatch: pytest.MonkeyPatch) -> None:
    """出站 body 账密+clientId 原值透传（URL=SAAS_BASE_URL+登录路径），200 解析为契约 DTO。"""
    from authn.saas_client import HttpSaasIdpClient
    from saas_identity_platform_django.contract.models import LoginResponse

    seen: dict[str, Any] = {}

    def fake_request(method: str, url: str, json: Any = None, **_kw: Any) -> _FakeResp:
        seen.update({"method": method, "url": url, "json": json})
        return _FakeResp(200, SAAS_LOGIN_PAYLOAD)

    monkeypatch.setattr("authn.saas_client.httpx.request", fake_request)
    client = HttpSaasIdpClient(base_url="http://saas-test:5101")
    result = client.login("alice", "dev123456", "lab-management")
    assert seen["method"] == "POST"
    assert seen["url"] == "http://saas-test:5101/api/v1/auth/login"
    assert seen["json"] == {
        "username": "alice",
        "password": "dev123456",
        "clientId": "lab-management",
    }
    assert isinstance(result, LoginResponse)
    assert str(result.userId) == ALICE_ID  # 契约 DTO 解析 UUID，JSON 化后才是字符串


@pytest.mark.fn("M01.F04.I01")
def test_saas_client_status_mapping(monkeypatch: pytest.MonkeyPatch) -> None:
    """出站错误分流：saas 4xx → SaasRejectedError；5xx/连接失败 → SaasUnavailableError。"""
    import httpx

    from authn.saas_client import HttpSaasIdpClient, SaasRejectedError, SaasUnavailableError

    client = HttpSaasIdpClient(base_url="http://saas-test:5101")

    def status_resp(status_code: int) -> _FakeResp:
        return _FakeResp(status_code, {"error": "x"})

    for bad in (400, 401, 404, 422):
        monkeypatch.setattr(
            "authn.saas_client.httpx.request",
            lambda _m, _u, _s=bad, **_kw: status_resp(_s),
        )
        with pytest.raises(SaasRejectedError):
            client.login("alice", "dev123456", "lab-management")
    for bad in (500, 502, 503):
        monkeypatch.setattr(
            "authn.saas_client.httpx.request",
            lambda _m, _u, _s=bad, **_kw: status_resp(_s),
        )
        with pytest.raises(SaasUnavailableError):
            client.login("alice", "dev123456", "lab-management")
    monkeypatch.setattr(
        "authn.saas_client.httpx.request",
        lambda _m, _u, **_kw: (_ for _ in ()).throw(httpx.TransportError("boom")),
    )
    with pytest.raises(SaasUnavailableError):
        client.login("alice", "dev123456", "lab-management")
