"""admin_clients 域 6 op（切片批 T6）行为单测。

契约 SSOT：shared emit openapi admin-clients.tsp + CT tests/admin-clients-write.test.ts
黑盒仲裁（live 四方比对 django 参与面）：
- GET /admin/clients → 分页包装 {items,page,pageSize,total}（0 基；显式分页回显
  page=1&pageSize=2 → 1/2，CT I63）；行 12 键；status smallint 数字透传
- POST → 200 + 行；新 client status=1（数字）、scopes null、autoApprove false、
  validity 3600/86400（oracle 应用层默认，非 DB DEFAULT）；缺必填 → 400
  BAD_REQUEST 信封；重复 clientId → 409 CONFLICT
- GET /admin/clients/{clientId}（client_id 业务字符串列寻址，非 UUID id）→ 200；
  不存在 → 404 NOT_FOUND 信封；**status 回字符串**（oracle statusFromSmallint：
  1=active 其余 disabled）
- PATCH → 200 + updatedAt（status 回字符串）；空 patch 原样返回
- PATCH status：0/1 往返（status 数字透传）；缺 status → 400
- DELETE → 204；重复删 → 404
"""

from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient

SEED_USER = {"username": "alice", "password": "dev123456", "clientId": "lab-management"}

CLIENTS_URL = "/api/v1/admin/clients"
DEAD_ID = "00000000-0000-0000-0000-00000000dead"

CLIENT_ROW_KEYS = (
    "id",
    "clientId",
    "clientName",
    "grantTypes",
    "redirectUris",
    "scopes",
    "accessTokenValidity",
    "refreshTokenValidity",
    "autoApprove",
    "status",
    "createdAt",
    "updatedAt",
)


def _bearer_client() -> APIClient:
    """CT 同款：真实登录拿 accessToken 再挂 Bearer（alice）。"""
    api = APIClient()
    resp = api.post("/api/v1/auth/login", SEED_USER, format="json")
    assert resp.status_code == 200, resp.content
    body: dict[str, object] = resp.json()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {body['accessToken']}")
    return api


def _create_body(client_id: str) -> dict[str, object]:
    """CT I45 同款 payload（9/7 SSOT：grantTypes/redirectUris 是逗号串不是数组）。"""
    return {
        "clientId": client_id,
        "clientName": f"contract-test {client_id}",
        "clientSecret": "ct-secret",
        "grantTypes": "authorization_code",
        "redirectUris": "http://localhost:5201/callback",
    }


# ---------- M04.F01.I01 GET /admin/clients ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I01")
def test_clients_unauthenticated_401() -> None:
    assert APIClient().get(CLIENTS_URL).status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I01")
def test_clients_200_wrapper_and_row_keys() -> None:
    """CT I44：分页包装 + 行 12 键 + seed 至少 3 app（lab-management/erp/crm）。"""
    resp = _bearer_client().get(CLIENTS_URL)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert set(body) == {"items", "page", "pageSize", "total"}
    assert body["page"] == 0  # saas 家族 0 基
    assert body["pageSize"] == 20
    items = body["items"]
    assert isinstance(items, list) and len(items) >= 3
    for row in items:
        for key in CLIENT_ROW_KEYS:
            assert key in row, f"client 行缺 {key}"
        assert isinstance(row["status"], int)
        assert isinstance(row["autoApprove"], bool)


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I01")
def test_clients_explicit_pagination_echo() -> None:
    """CT I63：?page=1&pageSize=2 → 回显一致（page=1, pageSize=2），items ≤ 2。"""
    resp = _bearer_client().get(CLIENTS_URL, {"page": "1", "pageSize": "2"})
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["page"] == 1
    assert body["pageSize"] == 2
    assert len(body["items"]) <= 2


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I01")
def test_clients_created_at_desc_order() -> None:
    """oracle 排序 created_at DESC：新行排前（ORM 显式 created_at 定序——
    同测试事务内 PG now() 恒定，API 创建行会并列，显式值才可断言）。"""
    from datetime import timedelta

    from django.utils import timezone

    from entities import models as entities

    now = timezone.now()
    newer = f"ct-order-new-{uuid.uuid4().hex[:8]}"
    older = f"ct-order-old-{uuid.uuid4().hex[:8]}"
    entities.OauthClient.objects.create(
        client_id=newer,
        client_secret="s",
        client_name="n",
        grant_types="authorization_code",
        redirect_uris="http://x/cb",
        created_at=now,
        updated_at=now,
    )
    entities.OauthClient.objects.create(
        client_id=older,
        client_secret="s",
        client_name="n",
        grant_types="authorization_code",
        redirect_uris="http://x/cb",
        created_at=now - timedelta(days=1),
        updated_at=now - timedelta(days=1),
    )
    items = _bearer_client().get(CLIENTS_URL, {"pageSize": "100"}).json()["items"]
    ids = [row["clientId"] for row in items]
    assert ids.index(newer) < ids.index(older)


# ---------- M04.F01.I02 POST /admin/clients ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I02")
def test_client_create_200_full_shape() -> None:
    """CT I45：创 app → 200/201 + 字段齐全；新 client 必须 active(1)；
    oracle 应用层默认（scopes null / autoApprove false / 3600/86400）。"""
    client_id = f"ct-app-{uuid.uuid4().hex[:8]}"
    resp = _bearer_client().post(CLIENTS_URL, _create_body(client_id), format="json")
    assert resp.status_code in (200, 201), resp.content
    body = resp.json()
    for key in CLIENT_ROW_KEYS:
        assert key in body, f"app 行缺 {key}"
    assert body["clientId"] == client_id
    assert body["status"] == 1  # 数字（oracle：create 透传 smallint）
    assert body["scopes"] is None
    assert body["autoApprove"] is False
    assert body["accessTokenValidity"] == 3600
    assert body["refreshTokenValidity"] == 86400
    assert body["grantTypes"] == "authorization_code"
    assert body["redirectUris"] == "http://localhost:5201/callback"
    # 密钥不回明文（SSOT：密钥仅回指纹不返明文）
    assert "clientSecret" not in body


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I02")
def test_client_create_missing_fields_400() -> None:
    """CT I64：空 body → 400 + ErrorResponse 信封 {code,message}。"""
    resp = _bearer_client().post(CLIENTS_URL, {}, format="json")
    assert resp.status_code == 400
    body = resp.json()
    assert body["code"] == "BAD_REQUEST"
    assert "message" in body


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I02")
def test_client_create_non_dict_body_400() -> None:
    """T5 红测先例同款：非 dict JSON body（数组）→ 400 信封非 500。"""
    resp = _bearer_client().post(CLIENTS_URL, [1, 2], format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I02")
def test_client_create_duplicate_client_id_409() -> None:
    """clientId 平台唯一（DB 层唯一约束）→ 409 CONFLICT（oracle 镜像）。"""
    api = _bearer_client()
    client_id = f"ct-dup-{uuid.uuid4().hex[:8]}"
    first = api.post(CLIENTS_URL, _create_body(client_id), format="json")
    assert first.status_code in (200, 201), first.content
    second = api.post(CLIENTS_URL, _create_body(client_id), format="json")
    assert second.status_code == 409
    assert second.json()["code"] == "CONFLICT"


# ---------- M04.F01.I03 GET /admin/clients/{clientId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I03")
def test_client_detail_200_by_client_id_string() -> None:
    """CT I46：取自己创的 app → 200 + id 必填；寻址=clientId 字符串列。
    status 字符串形状（oracle detail GET statusFromSmallint 正典）。"""
    api = _bearer_client()
    client_id = f"ct-app-{uuid.uuid4().hex[:8]}"
    created = api.post(CLIENTS_URL, _create_body(client_id), format="json").json()
    resp = api.get(f"{CLIENTS_URL}/{client_id}")
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert not isinstance(body, list)
    assert body["id"] == created["id"]
    assert body["clientId"] == client_id
    assert body["status"] == "active"  # 字符串（oracle detail GET 正典）


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I03")
def test_client_detail_dead_404_envelope() -> None:
    """CT I46/I65：不存在 id → 404 + 信封 {code,message}（UUID 形状也走视图）。"""
    resp = _bearer_client().get(f"{CLIENTS_URL}/{DEAD_ID}")
    assert resp.status_code == 404
    body = resp.json()
    assert body["code"] == "NOT_FOUND"
    assert "message" in body


# ---------- M04.F01.I04 PATCH /admin/clients/{clientId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I04")
def test_client_patch_name_200() -> None:
    """CT I47：改 clientName → 200 + updatedAt 必填；status 回字符串。"""
    api = _bearer_client()
    client_id = f"ct-app-{uuid.uuid4().hex[:8]}"
    api.post(CLIENTS_URL, _create_body(client_id), format="json")
    resp = api.patch(
        f"{CLIENTS_URL}/{client_id}", {"clientName": f"renamed-{client_id}"}, format="json"
    )
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["updatedAt"] is not None
    assert body["clientName"] == f"renamed-{client_id}"
    assert body["status"] == "active"


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I04")
def test_client_patch_dead_404() -> None:
    resp = _bearer_client().patch(f"{CLIENTS_URL}/{DEAD_ID}", {"clientName": "noop"}, format="json")
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I04")
def test_client_patch_empty_body_returns_existing() -> None:
    """oracle：patch 只剩 updatedAt 无变化 → 原样返回（不落写）。"""
    api = _bearer_client()
    client_id = f"ct-app-{uuid.uuid4().hex[:8]}"
    created = api.post(CLIENTS_URL, _create_body(client_id), format="json").json()
    resp = api.patch(f"{CLIENTS_URL}/{client_id}", {}, format="json")
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["clientName"] == created["clientName"]
    assert body["updatedAt"] == created["updatedAt"]


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I04")
def test_client_patch_non_dict_body_400() -> None:
    """T5 红测先例同款：非 dict JSON body（字符串）→ 400 信封非 500。"""
    resp = _bearer_client().patch(f"{CLIENTS_URL}/lab-management", "not-a-dict", format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


# ---------- M04.F02.I01 PATCH /admin/clients/{clientId}/status ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F02.I01")
def test_client_status_roundtrip() -> None:
    """CT I49：active → disabled → active 往返，status 数字透传。"""
    api = _bearer_client()
    client_id = f"ct-app-{uuid.uuid4().hex[:8]}"
    api.post(CLIENTS_URL, _create_body(client_id), format="json")
    off = api.patch(f"{CLIENTS_URL}/{client_id}/status", {"status": 0}, format="json")
    assert off.status_code == 200, off.content
    assert off.json()["status"] == 0
    on = api.patch(f"{CLIENTS_URL}/{client_id}/status", {"status": 1}, format="json")
    assert on.status_code == 200, on.content
    assert on.json()["status"] == 1


@pytest.mark.django_db
@pytest.mark.fn("M04.F02.I01")
def test_client_status_missing_body_400() -> None:
    resp = _bearer_client().patch(f"{CLIENTS_URL}/lab-management/status", {}, format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


@pytest.mark.django_db
@pytest.mark.fn("M04.F02.I01")
def test_client_status_dead_404() -> None:
    resp = _bearer_client().patch(f"{CLIENTS_URL}/{DEAD_ID}/status", {"status": 1}, format="json")
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


# ---------- M04.F01.I05 DELETE /admin/clients/{clientId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I05")
def test_client_delete_204_then_repeat_404() -> None:
    """CT I48：删 → 204 + 重复删 → 404（幂等）。"""
    api = _bearer_client()
    client_id = f"ct-del-{uuid.uuid4().hex[:8]}"
    created = api.post(CLIENTS_URL, _create_body(client_id), format="json")
    assert created.status_code in (200, 201), created.content
    first = api.delete(f"{CLIENTS_URL}/{client_id}")
    assert first.status_code == 204, first.content
    second = api.delete(f"{CLIENTS_URL}/{client_id}")
    assert second.status_code == 404
