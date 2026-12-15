"""oauth 域 2 op（M04.F03.I01 authorize / M04.F03.I02 token）行为单测（切片批 T3）。

契约 SSOT：shared emit openapi + CT tests/oauth.test.ts 断言（黑盒仲裁）：
- authorize 合法 clientId + Bearer → 200 {code, state}（code 一次性 ac_<uuid>）；
  未知 clientId 400 / 非白名单 redirect 400 / 缺空 scope 400（2026-12-08 人裁③，
  家族正典 400 非 fastapi 422）/ 无认证 401（禁匿名签 code）；无 body tenantId
  200（code 绑认证身份，tenantId 取 Principal claim，body tenantId 忽略）
- token 双 grant（rails app/services/oauth/token_service.rb 全镜像）：
  authorization_code 一次性消费（重放/过期/redirect 不一致均 400 INVALID_GRANT）；
  refresh_token rotate（revoked 400，旧行标 revoked，新对沿 tenant 继承 scope）；
  token 端点匿名（rails SecurityConfig 独立 permitAll 链镜像），错误 400
  {code: INVALID_CLIENT/INVALID_GRANT/INVALID_REQUEST/UNSUPPORTED_GRANT_TYPE}。
家族语义（rails AuthorizeService/TokenService 镜像）：code "ac_<uuid>" 5 分钟；
  redirect 白名单精确相等或前缀+'?'（子路径不算）；code 绑 clientId。
"""

from __future__ import annotations

import uuid
from typing import Any

import jwt as pyjwt
import pytest
from django.conf import settings as dj_settings
from rest_framework.test import APIClient

AUTHORIZE_URL = "/api/v1/oauth/authorize"
TOKEN_URL = "/api/v1/oauth/token"
SEED_USER = {"username": "alice", "password": "dev123456", "clientId": "lab-management"}

ALICE_ID = uuid.UUID("00000000-0000-0000-0000-b00000000001")
CLIENT_ID = "lab-management"
REDIRECT_URI = "http://localhost:5201/callback"
SCOPE = "lab.read"

OAUTH_BODY: dict[str, str] = {
    "clientId": CLIENT_ID,
    "redirectUri": REDIRECT_URI,
    "responseType": "code",
    "scope": SCOPE,
    "state": "contract-test",
    "tenantId": "00000000-0000-0000-0000-000000000001",
}


def _bearer_client() -> tuple[APIClient, str]:
    """CT 同款：走真实登录拿 accessToken 再挂 Bearer（code 绑认证身份）。
    返回 (api, currentTenantId)——alice 首条 active membership = acme。"""
    api = APIClient()
    resp = api.post("/api/v1/auth/login", SEED_USER, format="json")
    assert resp.status_code == 200, resp.content
    body: dict[str, Any] = resp.json()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {body['accessToken']}")
    return api, str(body["currentTenantId"])


def _authorize(api: APIClient, **overrides: str) -> Any:
    return api.post(AUTHORIZE_URL, {**OAUTH_BODY, **overrides}, format="json")


def _exchange(code: str, **overrides: str) -> Any:
    payload: dict[str, str] = {
        "grantType": "authorization_code",
        "code": code,
        "clientId": CLIENT_ID,
        "redirectUri": REDIRECT_URI,
    }
    payload.update(overrides)
    return APIClient().post(TOKEN_URL, payload, format="json")


def _decode(token: str) -> dict[str, Any]:
    claims: dict[str, Any] = pyjwt.decode(
        token,
        dj_settings.JWT_SIGNING_KEY,
        algorithms=["HS256"],
        issuer=dj_settings.JWT_ISSUER,
        audience=dj_settings.JWT_AUDIENCE,
    )
    return claims


# ---------- M04.F03.I01 POST /oauth/authorize ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I01")
def test_authorize_200_code_state_persists_one_shot_code() -> None:
    from entities import models as entities

    api, tenant_id = _bearer_client()
    resp = _authorize(api)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert set(body) == {"code", "state"}
    assert body["state"] == "contract-test"
    assert body["code"].startswith("ac_")
    row = entities.OauthCode.objects.filter(code=body["code"]).first()
    assert row is not None
    assert row.client_id == CLIENT_ID
    assert row.user_id == ALICE_ID
    assert str(row.tenant_id) == tenant_id
    assert row.redirect_uri == REDIRECT_URI
    assert row.scope == SCOPE


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I01")
def test_authorize_no_body_tenant_id_200_binds_principal() -> None:
    """2026-09-15 收敛回归：登录页跳板形状无 body tenantId（shared
    AuthorizeCodeRequest 无 tenantId 字段）——code 绑认证身份，body tenantId 忽略。"""
    from entities import models as entities

    api, tenant_id = _bearer_client()
    body = {k: v for k, v in OAUTH_BODY.items() if k != "tenantId"}
    resp = api.post(AUTHORIZE_URL, body, format="json")
    assert resp.status_code == 200, resp.content
    assert resp.json()["state"] == "contract-test"
    row = entities.OauthCode.objects.filter(code=resp.json()["code"]).first()
    assert row is not None
    assert str(row.tenant_id) == tenant_id
    assert row.user_id == ALICE_ID


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I01")
def test_authorize_unknown_client_400() -> None:
    api, _ = _bearer_client()
    resp = _authorize(api, clientId="no-such-client")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I01")
def test_authorize_redirect_not_whitelisted_400() -> None:
    api, _ = _bearer_client()
    resp = _authorize(api, redirectUri="https://evil.example.com/cb")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I01")
def test_authorize_redirect_whitelist_prefix_query_allowed() -> None:
    """rails mirror：白名单精确相等 或 前缀+'?' 边界（子路径不算）。"""
    api, _ = _bearer_client()
    resp = _authorize(api, redirectUri=REDIRECT_URI + "?next=/deep")
    assert resp.status_code == 200, resp.content
    subpath = _authorize(api, redirectUri=REDIRECT_URI + "/subpath")
    assert subpath.status_code == 400


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I01")
def test_authorize_missing_scope_400_family_canonical() -> None:
    """2026-12-08 人裁③：scope 必填——缺/空 400 验证层拒绝（家族正典，非 fastapi
    422），不落 code 行。"""
    from entities import models as entities

    api, _ = _bearer_client()
    body = {k: v for k, v in OAUTH_BODY.items() if k != "scope"}
    resp = api.post(AUTHORIZE_URL, body, format="json")
    assert resp.status_code == 400
    blank = _authorize(api, scope="")
    assert blank.status_code == 400
    assert entities.OauthCode.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I01")
def test_authorize_response_type_must_be_code_400() -> None:
    api, _ = _bearer_client()
    resp = _authorize(api, responseType="token")
    assert resp.status_code == 400


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I01")
def test_authorize_unauthenticated_401_no_anonymous_code() -> None:
    """CT：无 session/Bearer 拒签 code（禁匿名签 code）→ 401。"""
    from entities import models as entities

    resp = APIClient().post(AUTHORIZE_URL, OAUTH_BODY, format="json")
    assert resp.status_code == 401
    assert entities.OauthCode.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I01")
def test_authorize_invalid_bearer_401() -> None:
    resp = APIClient().post(
        AUTHORIZE_URL, OAUTH_BODY, format="json", HTTP_AUTHORIZATION="Bearer not-a-jwt"
    )
    assert resp.status_code == 401


# ---------- M04.F03.I02 POST /oauth/token ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I02")
def test_token_exchange_200_full_shape_persists_pair() -> None:
    from entities import models as entities

    api, tenant_id = _bearer_client()
    resp = _authorize(api)
    assert resp.status_code == 200, resp.content
    code = resp.json()["code"]
    token_resp = _exchange(code, tenantId=OAUTH_BODY["tenantId"])
    assert token_resp.status_code == 200, token_resp.content
    body = token_resp.json()
    assert set(body) == {
        "accessToken",
        "refreshToken",
        "tokenType",
        "expiresIn",
        "scope",
        "userId",
        "clientId",
        "tenantId",
    }
    assert body["tokenType"] == "Bearer"
    assert body["expiresIn"] == dj_settings.JWT_TTL_SECONDS
    assert body["scope"] == SCOPE
    assert body["userId"] == str(ALICE_ID)
    assert body["clientId"] == CLIENT_ID
    assert body["tenantId"] == tenant_id
    # code 一次性消费：行已删
    assert entities.OauthCode.objects.filter(code=code).count() == 0
    # token 对落库（rails persist_token_pair 镜像：access "n/a" 1h + refresh rt_ 30d，
    # 两行带 tenantId，access 行锚定 scope）
    rt = entities.OauthRefreshToken.objects.get(refresh_token=body["refreshToken"])
    assert rt.refresh_token.startswith("rt_")
    assert rt.revoked is False
    assert str(rt.tenant_id) == tenant_id
    access = entities.OauthAccessToken.objects.get(id=rt.access_token_id)
    assert access.access_token == "n/a"
    assert access.token_id.startswith("at_")
    assert access.scope == SCOPE
    assert access.user_id == ALICE_ID
    assert str(access.tenant_id) == tenant_id
    # accessToken 本地 mint 可验签（T2 claims 同构：sub/tenant_id/iss/aud）
    claims = _decode(body["accessToken"])
    assert claims["sub"] == str(ALICE_ID)
    assert claims["tenant_id"] == tenant_id


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I02")
def test_token_no_body_tenant_id_200() -> None:
    """2026-09-15 收敛回归：TokenRequest 无 tenantId 字段——统一忽略 body tenantId，
    user/tenant 取 code 行绑定值。"""
    api, _ = _bearer_client()
    code = _authorize(api).json()["code"]
    resp = _exchange(code)  # 刻意不带 tenantId
    assert resp.status_code == 200, resp.content
    body = resp.json()
    for key in ("accessToken", "tokenType", "expiresIn", "scope"):
        assert key in body


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I02")
def test_token_replayed_code_400_invalid_grant() -> None:
    api, _ = _bearer_client()
    code = _authorize(api).json()["code"]
    assert _exchange(code).status_code == 200
    replay = _exchange(code)
    assert replay.status_code == 400
    assert replay.json()["code"] == "INVALID_GRANT"


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I02")
def test_token_redirect_uri_mismatch_400_invalid_grant() -> None:
    """RFC 6749 §4.1.3：token 交换的 redirectUri 必须与 authorize 一致。"""
    api, _ = _bearer_client()
    code = _authorize(api, redirectUri="http://localhost:5201/login").json()["code"]
    resp = _exchange(code)
    assert resp.status_code == 400
    assert resp.json()["code"] == "INVALID_GRANT"


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I02")
def test_token_code_binds_client_400_invalid_grant() -> None:
    """code 绑 clientId：lab-management 签的 code 拿 erp 的 clientId 交换 → 400。"""
    api, _ = _bearer_client()
    code = _authorize(api).json()["code"]
    resp = _exchange(code, clientId="erp")
    assert resp.status_code == 400
    assert resp.json()["code"] == "INVALID_GRANT"


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I02")
def test_token_missing_code_or_redirect_400_invalid_request() -> None:
    api, _ = _bearer_client()
    code = _authorize(api).json()["code"]
    no_code = APIClient().post(
        TOKEN_URL,
        {"grantType": "authorization_code", "clientId": CLIENT_ID, "redirectUri": REDIRECT_URI},
        format="json",
    )
    assert no_code.status_code == 400
    assert no_code.json()["code"] == "INVALID_REQUEST"
    no_uri = _exchange(code, redirectUri="")
    assert no_uri.status_code == 400
    assert no_uri.json()["code"] == "INVALID_REQUEST"


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I02")
def test_token_unknown_client_400_invalid_client() -> None:
    resp = _exchange("ac_does-not-matter", clientId="no-such-client")
    assert resp.status_code == 400
    assert resp.json()["code"] == "INVALID_CLIENT"


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I02")
def test_token_unsupported_grant_type_400() -> None:
    resp = APIClient().post(
        TOKEN_URL, {"grantType": "password", "clientId": CLIENT_ID}, format="json"
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "UNSUPPORTED_GRANT_TYPE"


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I02")
def test_token_refresh_rotate_200_inherits_tenant_and_scope() -> None:
    from entities import models as entities

    api, tenant_id = _bearer_client()
    code = _authorize(api).json()["code"]
    first = _exchange(code).json()
    rt1 = first["refreshToken"]
    resp = APIClient().post(
        TOKEN_URL,
        {
            "grantType": "refresh_token",
            "refreshToken": rt1,
            "clientId": CLIENT_ID,
            "tenantId": OAUTH_BODY["tenantId"],
        },
        format="json",
    )
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["refreshToken"] != rt1
    assert body["scope"] == SCOPE  # scope 从 access 行继承
    assert body["tokenType"] == "Bearer"
    assert body["userId"] == str(ALICE_ID)
    assert body["tenantId"] == tenant_id
    # rotate：旧行标 revoked，新行未 revoked 且沿 tenant（refresh rotate 继承语义）
    old = entities.OauthRefreshToken.objects.get(refresh_token=rt1)
    assert old.revoked is True
    new = entities.OauthRefreshToken.objects.get(refresh_token=body["refreshToken"])
    assert new.revoked is False
    assert str(new.tenant_id) == tenant_id
    claims = _decode(body["accessToken"])
    assert claims["sub"] == str(ALICE_ID)
    assert claims["tenant_id"] == tenant_id


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I02")
def test_token_refresh_revoked_replay_400_invalid_grant() -> None:
    api, _ = _bearer_client()
    code = _authorize(api).json()["code"]
    rt1 = _exchange(code).json()["refreshToken"]
    rotate = APIClient().post(
        TOKEN_URL,
        {"grantType": "refresh_token", "refreshToken": rt1, "clientId": CLIENT_ID},
        format="json",
    )
    assert rotate.status_code == 200
    replay = APIClient().post(
        TOKEN_URL,
        {"grantType": "refresh_token", "refreshToken": rt1, "clientId": CLIENT_ID},
        format="json",
    )
    assert replay.status_code == 400
    assert replay.json()["code"] == "INVALID_GRANT"


@pytest.mark.django_db
@pytest.mark.fn("M04.F03.I02")
def test_token_refresh_invalid_400_invalid_grant() -> None:
    # token 端点匿名（无 Bearer）也能打——rails permitAll 链镜像，错误走 400 非 401
    resp = APIClient().post(
        TOKEN_URL,
        {"grantType": "refresh_token", "refreshToken": "not-a-real-token", "clientId": CLIENT_ID},
        format="json",
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "INVALID_GRANT"
