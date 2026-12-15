"""auth 域 2 op（M01.F04.I01 login / I06 logout）本地验密单测（切片批 T2 返工 round 1）。

架构裁决（controller round 1）：saasp 家族六栈正典全**本地验密**（rails/laravel
LoginService 全文镜像）——查询 SysUser 本地校验 + 本地 mint JWT；不是 lab 家族的
代理 saas IdP 形（plan T2 原文系 lab 语言误植入）。

契约 SSOT：shared emit openapi（contract DTO 区 = 形状真源）+ CT tests/auth.test.ts
断言（黑盒仲裁）：
- login 正确凭证 200 + LoginResponse 必填字段齐全（tokenType=Bearer /
  expiresIn=JWT_TTL_SECONDS=3600 / availableTenants 行 = TenantMembership 六键）；
- 错密码 401 全等（家族约定）；未知用户同形状（禁用户枚举分叉）；登出 200/204。
家族语义（rails app/services/auth/login_service.rb 镜像）：
- 密码校验 "plain:{password}" 前缀直等，否则 bcrypt（SysUser.password_matches 镜像）；
- tenantId = 首个 active(status=1) membership 且 tenant 本身 active，否则 403；
- availableTenants：active memberships，clientId 有订阅集则过滤到订阅内；
- token 对落库：access 行 access_token="n/a"，refresh 行 rt_<uuid> 30 天，两行带
  tenantId（refresh rotate 继承语义，rails persist_token_pair 镜像）。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import jwt as pyjwt
import pytest
from rest_framework.test import APIClient

LOGIN_URL = "/api/v1/auth/login"
LOGOUT_URL = "/api/v1/auth/logout"
SEED_USER = {"username": "alice", "password": "dev123456", "clientId": "lab-management"}

ALICE_ID = "00000000-0000-0000-0000-b00000000001"
ACME_ID = "00000000-0000-0000-0000-000000000001"
MEMBER_ID = "00000000-0000-0000-0000-c00000000001"
ROLE_ID = "00000000-0000-0000-0000-a00000000001"


def _iso_ms(dt: datetime) -> str:
    """toISOString 同形（毫秒精度 + Z）；Django 读回为 TIME_ZONE aware，归 UTC。"""
    utc = dt.astimezone(UTC)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


@pytest.fixture()
def api() -> APIClient:
    return APIClient()


# ---------- 密码校验镜像（SysUser.password_matches，rails password_matches? 同语义） ----------


@pytest.mark.fn("M01.F04.I01")
def test_password_matches_family_semantics() -> None:
    from authn.service import password_matches

    assert password_matches("plain:dev123456", "dev123456")  # 前缀直等
    assert not password_matches("plain:dev123456", "wrong")  # 前缀不等
    import bcrypt

    real = bcrypt.hashpw(b"dev123456", bcrypt.gensalt()).decode()
    assert password_matches(real, "dev123456")  # bcrypt 兜底分支
    assert not password_matches(real, "wrong")
    assert not password_matches("garbage-not-a-hash", "dev123456")  # InvalidHash → False


# ---------- M01.F04.I01 POST /auth/login ----------


@pytest.mark.django_db
@pytest.mark.fn("M01.F04.I01")
def test_login_200_full_contract_shape(api: APIClient) -> None:
    from config import settings as dj_settings
    from entities import models as entities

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
    assert body["expiresIn"] == dj_settings.JWT_TTL_SECONDS == 3600
    assert body["userId"] == ALICE_ID
    assert body["currentTenantId"] == ACME_ID
    assert body["clientId"] == "lab-management"
    # user 子形状（nextjs 正典：契约 SysUser 六键，email None 剔除）
    alice = entities.SysUser.objects.get(id=ALICE_ID)
    assert body["user"]["id"] == ALICE_ID
    assert body["user"]["username"] == "alice"
    assert body["user"]["email"] == alice.email
    assert body["user"]["status"] == "active"
    assert body["user"]["createdAt"] == _iso_ms(alice.created_at)
    assert body["user"]["updatedAt"] == _iso_ms(alice.updated_at)
    # availableTenants 行 = TenantMembership 六键（ADR-0032 扁平）。
    # 种子 alice 有两条 active membership（acme c...0001 + tenant 0002 c...0006），
    # TenantApplication 无种子 → clientId 无订阅集 → 不过滤（rails 正典）→ 两行全出，
    # 按 created_at 排序 acme（currentTenantId）在前。
    rows = body["availableTenants"]
    assert isinstance(rows, list) and len(rows) == 2
    row = rows[0]
    for key in ("id", "userId", "tenantId", "roleIds", "status", "joinedAt"):
        assert row.get(key) is not None, f"availableTenants 行缺 {key}"
    assert row["id"] == MEMBER_ID
    assert row["tenantId"] == ACME_ID
    assert row["roleIds"] == [ROLE_ID]
    assert row["status"] == "active"
    member = entities.TenantMember.objects.get(id=MEMBER_ID)
    assert row["joinedAt"] == _iso_ms(member.created_at)
    assert rows[1]["tenantId"] == "00000000-0000-0000-0000-000000000002"
    # accessToken = 本地 mint 的真 JWT（claims 家族形状：sub/tenant_id/iss/aud）
    claims: dict[str, Any] = pyjwt.decode(
        body["accessToken"],
        dj_settings.JWT_SIGNING_KEY,
        algorithms=["HS256"],
        issuer=dj_settings.JWT_ISSUER,
        audience=dj_settings.JWT_AUDIENCE,
    )
    assert claims["sub"] == ALICE_ID
    assert claims["tenant_id"] == ACME_ID
    # refreshToken = rt_<uuid> 不透明串（rails persist_token_pair 镜像）
    assert body["refreshToken"].startswith("rt_")
    # token 对落库（refresh rotate 继承语义：两行都带 tenantId）
    access = entities.OauthAccessToken.objects.get(client_id="lab-management", user_id=ALICE_ID)
    assert access.access_token == "n/a"
    assert access.token_id.startswith("at_")
    assert str(access.tenant_id) == ACME_ID
    assert access.revoked is False
    refresh = entities.OauthRefreshToken.objects.get(refresh_token=body["refreshToken"])
    assert str(refresh.tenant_id) == ACME_ID
    assert str(refresh.access_token_id) == str(access.id)


@pytest.mark.django_db
@pytest.mark.fn("M01.F04.I01")
def test_login_unknown_user_same_401_shape_as_wrong_password(api: APIClient) -> None:
    """未知用户与错密码同 401 同 body（不泄露存在性，rails/laravel 镜像）。"""
    wrong = api.post(LOGIN_URL, {**SEED_USER, "password": "wrong-password"}, format="json")
    unknown = api.post(LOGIN_URL, {**SEED_USER, "username": "no-such-user"}, format="json")
    assert wrong.status_code == 401
    assert unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["code"] == "INVALID_CREDENTIALS"


@pytest.mark.django_db
@pytest.mark.fn("M01.F04.I01")
def test_login_membership_not_active_403(api: APIClient) -> None:
    """status 非 active 语义：membership 非 active（或缺失）→ 403（rails AccessDenied 镜像）。"""
    from entities import models as entities

    ghost = entities.SysUser.objects.create(
        id=uuid.uuid4(),
        username="dj-auth-invited",
        password="plain:dev123456",
        status=1,
    )
    # invited(status=2) membership 不算 active → 403
    entities.TenantMember.objects.create(
        id=uuid.uuid4(), tenant_id=ACME_ID, user_id=ghost.id, status=2
    )
    resp = api.post(LOGIN_URL, {**SEED_USER, "username": ghost.username}, format="json")
    assert resp.status_code == 403
    assert resp.json()["code"] == "FORBIDDEN"

    lonely = entities.SysUser.objects.create(
        id=uuid.uuid4(),
        username="dj-auth-lonely",
        password="plain:dev123456",
        status=1,
    )
    resp = api.post(LOGIN_URL, {**SEED_USER, "username": lonely.username}, format="json")
    assert resp.status_code == 403
    assert resp.json()["code"] == "FORBIDDEN"


@pytest.mark.django_db
@pytest.mark.fn("M01.F04.I01")
def test_login_unknown_client_400(api: APIClient) -> None:
    """未知 clientId → 400（rails ArgumentError / laravel InvalidArgumentException 镜像）。"""
    resp = api.post(LOGIN_URL, {**SEED_USER, "clientId": "no-such-client"}, format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


@pytest.mark.django_db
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
