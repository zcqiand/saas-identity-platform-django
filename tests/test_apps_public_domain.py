"""apps_public 域 1 op（切片批 T7）行为单测。

契约 SSOT：shared emit openapi clients.tsp + CT tests/apps-public.test.ts
黑盒仲裁（live 四方比对 django 参与面）：
- GET /api/v1/clients/{clientId} → 200 单对象 OAuthClientPublicInfo
  {clientId, clientName, status}（恰 3 键，oracle 正典；status smallint 透传）
- 匿名可达（树注记「公开端点匿名可读」；nextjs oracle 无任何 auth 调用）——
  CT 探针带 Bearer 探 200，但公开面姿态按 oracle：无鉴权强制
- 未知 clientId → 404 NOT_FOUND 信封；disabled(status=0) client → 404
  （oracle where status=1 过滤镜像）
"""

from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient

SEED_USER = {"username": "alice", "password": "dev123456", "clientId": "lab-management"}

LAB_MANAGEMENT = "lab-management"
CLIENT_URL = f"/api/v1/clients/{LAB_MANAGEMENT}"


def _bearer_client() -> APIClient:
    api = APIClient()
    resp = api.post("/api/v1/auth/login", SEED_USER, format="json")
    assert resp.status_code == 200, resp.content
    body: dict[str, object] = resp.json()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {body['accessToken']}")
    return api


# ---------- M04.F01.I06 GET /clients/{clientId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I06")
def test_get_client_public_anonymous_200() -> None:
    """CT I06：seed lab-management → 200 单对象；恰 3 键；clientId 回带。"""
    api = APIClient()  # 匿名：不挂 Bearer（公开端点姿态）
    resp = api.get(CLIENT_URL)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert not isinstance(body, list)
    assert set(body) == {"clientId", "clientName", "status"}
    assert body["clientId"] == LAB_MANAGEMENT
    assert isinstance(body["clientName"], str)
    assert body["status"] == 1


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I06")
def test_get_client_public_bearer_also_200() -> None:
    """CT 探针带 Bearer 探（公开端点 200 走通）。"""
    resp = _bearer_client().get(CLIENT_URL)
    assert resp.status_code == 200, resp.content
    assert resp.json()["clientId"] == LAB_MANAGEMENT


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I06")
def test_get_client_public_unknown_404() -> None:
    resp = APIClient().get("/api/v1/clients/no-such-app-x")
    assert resp.status_code == 404
    body = resp.json()
    assert body["code"] == "NOT_FOUND"
    # oracle 引号形状（review round 1 Minor #5）：App '<id>' not found
    assert body["message"] == "App 'no-such-app-x' not found"


@pytest.mark.django_db
@pytest.mark.fn("M04.F01.I06")
def test_get_client_public_disabled_404() -> None:
    """oracle where status=1：disabled client 公开面 → 404（自建行，事务回滚）。"""
    api = _bearer_client()
    client_id = f"ct-pub-{uuid.uuid4().hex[:10]}"
    created = api.post(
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
    assert created.status_code in (200, 201), created.content
    off = api.patch(f"/api/v1/admin/clients/{client_id}/status", {"status": 0}, format="json")
    assert off.status_code == 200, off.content
    resp = api.get(f"/api/v1/clients/{client_id}")
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"
