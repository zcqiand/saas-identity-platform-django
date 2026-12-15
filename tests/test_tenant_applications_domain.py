"""tenant_applications 域 4 op（切片批 T7）行为单测。

契约 SSOT：shared emit openapi tenant-applications.tsp + CT
tests/tenant-applications.test.ts 黑盒仲裁（live 四方比对 django 参与面）：
- GET /tenants/{t}/applications → 分页包装 {items,page,pageSize,total}（0 基）；
  行 id/clientId/tenantId/status/createdAt 必填且 createdAt 非 null
- POST 订阅 → 201 + 行；expireTime 落库回读（2030-01-01 前缀）；未知 clientId
  → 404；重复订阅同 clientId → 400（CT 钉死非 nextjs target 档位，rails 正典），
  message 禁泄漏 DB 诊断；缺 clientId → 400
- PATCH {status, expireTime?} → 200 + status/expireTime 回读；不带 expireTime
  的 partial-update 不改旧值；未知 clientId → 404
- DELETE → 204；重复删 → 404（nextjs oracle 语义）
"""

from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient

SEED_USER = {"username": "alice", "password": "dev123456", "clientId": "lab-management"}

ACME_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
GLOBEX_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")
DEAD_CLIENT = "00000000-0000-0000-0000-00000000dead"

APPLICATIONS_URL = f"/api/v1/tenants/{ACME_ID}/applications"

APP_ROW_KEYS = ("id", "clientId", "tenantId", "status", "createdAt")


def _bearer_client() -> APIClient:
    """CT 同款：真实登录拿 accessToken 再挂 Bearer（alice，claim tenant=acme）。"""
    api = APIClient()
    resp = api.post("/api/v1/auth/login", SEED_USER, format="json")
    assert resp.status_code == 200, resp.content
    body: dict[str, object] = resp.json()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {body['accessToken']}")
    return api


def _create_client(api: APIClient) -> str:
    """订阅 FK 目标：先 POST /admin/clients 注册（CT I75 前置同款）。"""
    client_id = f"ct-app-{uuid.uuid4().hex[:10]}"
    resp = api.post(
        "/api/v1/admin/clients",
        {
            "clientId": client_id,
            "clientName": f"contract-test {client_id}",
            "clientSecret": "ct-secret",
            "grantTypes": "authorization_code",
            "redirectUris": "http://localhost:5201/callback",
        },
        format="json",
    )
    assert resp.status_code in (200, 201), resp.content
    return client_id


# ---------- M00.F05.I01 GET /tenants/{t}/applications ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F05.I01")
def test_applications_unauthenticated_401() -> None:
    assert APIClient().get(APPLICATIONS_URL).status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M00.F05.I01")
def test_applications_403_tenant_mismatch() -> None:
    """path tenantId != JWT tenant_id claim → 403（rails TenantGuard 家族镜像）。"""
    resp = _bearer_client().get(f"/api/v1/tenants/{GLOBEX_ID}/applications")
    assert resp.status_code == 403
    assert resp.json()["code"] == "FORBIDDEN"


@pytest.mark.django_db
@pytest.mark.fn("M00.F05.I01")
def test_applications_200_wrapper_and_row_keys() -> None:
    """CT I74：分页包装 + 行必填键；createdAt 契约 REQUIRED 不得为 null。"""
    resp = _bearer_client().get(APPLICATIONS_URL)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert set(body) == {"items", "page", "pageSize", "total"}
    assert body["page"] == 0  # saas 家族 0 基
    assert body["pageSize"] == 20
    items = body["items"]
    assert isinstance(items, list)
    for row in items:
        for key in APP_ROW_KEYS:
            assert key in row, f"application 行缺 {key}"
        assert row["createdAt"] is not None
        assert isinstance(row["status"], int)


@pytest.mark.django_db
@pytest.mark.fn("M00.F05.I01")
def test_applications_explicit_pagination_echo() -> None:
    """?page=1&pageSize=2 → 回显一致（0 基语义，与 roles/admin 同族）。"""
    api = _bearer_client()
    for _ in range(3):
        client_id = _create_client(api)
        created = api.post(APPLICATIONS_URL, {"clientId": client_id}, format="json")
        assert created.status_code == 201, created.content
    resp = api.get(APPLICATIONS_URL, {"page": "1", "pageSize": "2"})
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["page"] == 1
    assert body["pageSize"] == 2
    assert len(body["items"]) <= 2


# ---------- M00.F05.I02 POST /tenants/{t}/applications ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F05.I02")
def test_subscribe_201_full_shape_with_expire_time() -> None:
    """CT I75：订阅 → 200/201 + 字段齐全；expireTime 落库回读（2030 前缀）。"""
    api = _bearer_client()
    client_id = _create_client(api)
    resp = api.post(
        APPLICATIONS_URL,
        {"clientId": client_id, "expireTime": "2030-01-01T00:00:00Z"},
        format="json",
    )
    assert resp.status_code in (200, 201), resp.content
    body = resp.json()
    for key in APP_ROW_KEYS:
        assert key in body, f"application 行缺 {key}"
    assert body["clientId"] == client_id
    assert body["tenantId"] == str(ACME_ID)
    assert body["status"] == 1
    assert body["createdAt"] is not None
    assert str(body["expireTime"]).startswith("2030-01-01")
    # teardown 兜底：删订阅（child）再删 client（parent）
    api.delete(f"{APPLICATIONS_URL}/{client_id}")
    api.delete(f"/api/v1/admin/clients/{client_id}")


@pytest.mark.django_db
@pytest.mark.fn("M00.F05.I02")
def test_subscribe_unknown_client_404() -> None:
    """未知 clientId → 404（FK 目标先行校验，禁盲插撞 DB FK 500）。"""
    resp = _bearer_client().post(APPLICATIONS_URL, {"clientId": "no-such-client-x"}, format="json")
    assert resp.status_code == 404
    body = resp.json()
    assert body["code"] == "NOT_FOUND"
    assert "message" in body


@pytest.mark.django_db
@pytest.mark.fn("M00.F05.I02")
def test_subscribe_duplicate_400_clean_message() -> None:
    """CT I75 钉死：重复订阅非 nextjs target → 400（rails 正典 dup 预检）；
    message 禁泄漏 DB 诊断（constraint violation / duplicate key 等）。"""
    api = _bearer_client()
    client_id = _create_client(api)
    first = api.post(APPLICATIONS_URL, {"clientId": client_id}, format="json")
    assert first.status_code in (200, 201), first.content
    dup = api.post(APPLICATIONS_URL, {"clientId": client_id}, format="json")
    assert dup.status_code == 400
    message = str(dup.json().get("message", ""))
    for banned in ("constraint violation", "duplicate key", "uk_tenant_client", "详细"):
        assert banned not in message
    api.delete(f"{APPLICATIONS_URL}/{client_id}")
    api.delete(f"/api/v1/admin/clients/{client_id}")


@pytest.mark.django_db
@pytest.mark.fn("M00.F05.I02")
def test_subscribe_missing_client_id_400() -> None:
    """契约 SubscribeTenantApplicationRequest.clientId 必填 → 400 信封。"""
    resp = _bearer_client().post(APPLICATIONS_URL, {}, format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


@pytest.mark.django_db
@pytest.mark.fn("M00.F05.I02")
def test_subscribe_non_dict_body_400() -> None:
    """T5 红测先例同款：非 dict JSON body（数组）→ 400 信封非 500。"""
    resp = _bearer_client().post(APPLICATIONS_URL, [1, 2], format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


# ---------- M00.F05.I03 PATCH /tenants/{t}/applications/{clientId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F05.I03")
def test_update_status_and_expire_time_200() -> None:
    """CT I76：PATCH {status, expireTime} → 200 + status=0 + expireTime 回读。"""
    api = _bearer_client()
    client_id = _create_client(api)
    api.post(APPLICATIONS_URL, {"clientId": client_id}, format="json")
    resp = api.patch(
        f"{APPLICATIONS_URL}/{client_id}",
        {"status": 0, "expireTime": "2030-01-01T00:00:00Z"},
        format="json",
    )
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["status"] == 0
    assert "expireTime" in body  # SSOT TenantApplication.expireTime? 键在位
    assert str(body["expireTime"]).startswith("2030-01-01")
    api.delete(f"{APPLICATIONS_URL}/{client_id}")
    api.delete(f"/api/v1/admin/clients/{client_id}")


@pytest.mark.django_db
@pytest.mark.fn("M00.F05.I03")
def test_update_partial_keeps_expire_time() -> None:
    """CT I76 5.18 断言：PATCH 不带 expireTime → 旧值不变（partial-update）。"""
    api = _bearer_client()
    client_id = _create_client(api)
    api.post(
        APPLICATIONS_URL,
        {"clientId": client_id, "expireTime": "2030-01-01T00:00:00Z"},
        format="json",
    )
    resp = api.patch(f"{APPLICATIONS_URL}/{client_id}", {"status": 0}, format="json")
    assert resp.status_code == 200, resp.content
    assert str(resp.json()["expireTime"]).startswith("2030-01-01")
    api.delete(f"{APPLICATIONS_URL}/{client_id}")
    api.delete(f"/api/v1/admin/clients/{client_id}")


@pytest.mark.django_db
@pytest.mark.fn("M00.F05.I03")
def test_update_unknown_subscription_404() -> None:
    resp = _bearer_client().patch(f"{APPLICATIONS_URL}/{DEAD_CLIENT}", {"status": 1}, format="json")
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


@pytest.mark.django_db
@pytest.mark.fn("M00.F05.I03")
def test_update_invalid_status_400() -> None:
    """status 归一化表外的值 → 400（oracle normalizeStatus NaN 档）。"""
    api = _bearer_client()
    client_id = _create_client(api)
    api.post(APPLICATIONS_URL, {"clientId": client_id}, format="json")
    resp = api.patch(f"{APPLICATIONS_URL}/{client_id}", {"status": "nonsense"}, format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"
    api.delete(f"{APPLICATIONS_URL}/{client_id}")
    api.delete(f"/api/v1/admin/clients/{client_id}")


# ---------- M00.F05.I04 DELETE /tenants/{t}/applications/{clientId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F05.I04")
def test_remove_204_then_repeat_404() -> None:
    """CT I77：删 → 204/200；重复删 → 404（nextjs oracle 语义）。"""
    api = _bearer_client()
    client_id = _create_client(api)
    api.post(APPLICATIONS_URL, {"clientId": client_id}, format="json")
    first = api.delete(f"{APPLICATIONS_URL}/{client_id}")
    assert first.status_code in (200, 204), first.content
    second = api.delete(f"{APPLICATIONS_URL}/{client_id}")
    assert second.status_code == 404
    api.delete(f"/api/v1/admin/clients/{client_id}")
