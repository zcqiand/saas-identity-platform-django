"""admin_users domain tests (slice batch T6) -- GET /api/v1/admin/users.

Contract SSOT: shared admin-users.tsp + CT admin-users-search.test.ts
(live compare scoped to nextjs/springboot; django mirrors the nextjs oracle).
Canonical semantics per nextjs oracle (REQ-2026-046):

- query contains ilike on username/email (case-insensitive); empty query lists all
- pagination 0-based, page default 0, pageSize default 20 capped at 100
- item rows are SysUser 7 keys, no password key; status mapped to string via
  the oracle sysUserStatusFromSmallint: 2=invited / 0=disabled / else active
"""

from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient

SEED_USER = {"username": "alice", "password": "dev123456", "clientId": "lab-management"}

ADMIN_USERS_URL = "/api/v1/admin/users"

USER_ROW_KEYS = ("id", "username", "email", "mobile", "status", "createdAt", "updatedAt")


def _bearer_client() -> APIClient:
    """CT-style: real login for an accessToken, then attach Bearer (alice)."""
    api = APIClient()
    resp = api.post("/api/v1/auth/login", SEED_USER, format="json")
    assert resp.status_code == 200, resp.content
    body: dict[str, object] = resp.json()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {body['accessToken']}")
    return api


def _create_user(username: str, email: str | None = None, status: int = 1) -> str:
    """Create a sys_user row via ORM (test tx rollback; no leftovers)."""
    from entities import models as entities

    row = entities.SysUser.objects.create(
        username=username,
        password="plain:dev-password-123",
        email=email,
        status=status,
    )
    row.refresh_from_db()  # db_default readback (id/created_at/updated_at)
    return str(row.id)


# ---------- M01.F05.I01 GET /admin/users ----------


@pytest.mark.django_db
@pytest.mark.fn("M01.F05.I01")
def test_admin_users_unauthenticated_401() -> None:
    assert APIClient().get(ADMIN_USERS_URL).status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M01.F05.I01")
def test_admin_users_200_wrapper_no_password() -> None:
    """Page envelope + SysUser 7 keys, no password; seed users listed."""
    resp = _bearer_client().get(ADMIN_USERS_URL)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert set(body) == {"items", "page", "pageSize", "total"}
    assert isinstance(body["total"], int)
    items = body["items"]
    assert isinstance(items, list) and items
    for row in items:
        assert set(row) == set(USER_ROW_KEYS)
        assert "password" not in row
        assert isinstance(row["status"], str)


@pytest.mark.django_db
@pytest.mark.fn("M01.F05.I01")
def test_admin_users_query_contains_username() -> None:
    """query contains hits the self-created user (username ilike contains)."""
    api = _bearer_client()
    name = f"ct-search-{uuid.uuid4().hex[:8]}"
    user_id = _create_user(name, email=f"{name}@contract-test.io")
    resp = api.get(ADMIN_USERS_URL, {"query": name, "page": "0", "pageSize": "20"})
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["page"] == 0
    assert body["pageSize"] == 20
    hits = [row for row in body["items"] if row["username"] == name]
    assert len(hits) == 1
    assert hits[0]["id"] == user_id


@pytest.mark.django_db
@pytest.mark.fn("M01.F05.I01")
def test_admin_users_query_contains_email_case_insensitive() -> None:
    """email contains, case-insensitive (oracle ilike)."""
    api = _bearer_client()
    name = f"ct-email-{uuid.uuid4().hex[:8]}"
    _create_user(name, email=f"{name}@contract-test.io")
    resp = api.get(ADMIN_USERS_URL, {"query": "CONTRACT-TEST.IO"})
    assert resp.status_code == 200, resp.content
    hits = [row for row in resp.json()["items"] if row["username"] == name]
    assert len(hits) == 1


@pytest.mark.django_db
@pytest.mark.fn("M01.F05.I01")
def test_admin_users_status_mapping() -> None:
    """oracle sysUserStatusFromSmallint: 2=invited / 0=disabled / else active."""
    api = _bearer_client()
    name = f"ct-status-{uuid.uuid4().hex[:8]}"
    _create_user(name, status=2)
    resp = api.get(ADMIN_USERS_URL, {"query": name})
    assert resp.status_code == 200, resp.content
    row = next(row for row in resp.json()["items"] if row["username"] == name)
    assert row["status"] == "invited"
    name2 = f"ct-status0-{uuid.uuid4().hex[:8]}"
    _create_user(name2, status=0)
    resp2 = api.get(ADMIN_USERS_URL, {"query": name2})
    assert resp2.status_code == 200, resp2.content
    row2 = next(row for row in resp2.json()["items"] if row["username"] == name2)
    assert row2["status"] == "disabled"


@pytest.mark.django_db
@pytest.mark.fn("M01.F05.I01")
def test_admin_users_pagination_zero_based() -> None:
    """Zero-based pagination slice pin (review focus)."""
    api = _bearer_client()
    name_a = f"ct-page-a-{uuid.uuid4().hex[:8]}"
    name_b = f"ct-page-b-{uuid.uuid4().hex[:8]}"
    _create_user(name_a)
    _create_user(name_b)
    first = api.get(ADMIN_USERS_URL, {"query": "ct-page-", "page": "0", "pageSize": "1"})
    second = api.get(ADMIN_USERS_URL, {"query": "ct-page-", "page": "1", "pageSize": "1"})
    assert first.status_code == 200 and second.status_code == 200
    a = first.json()["items"][0]["username"]
    b = second.json()["items"][0]["username"]
    assert a != b
