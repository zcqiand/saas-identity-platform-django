"""tenant-members 域 7 op（切片批 T5）行为单测。

契约 SSOT：shared emit openapi + CT tenant-members 四文件黑盒仲裁。
分页 0 基、relink 复用语义、status 过滤、junction 写路径、403 守卫。
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

SEED_USER = {"username": "alice", "password": "dev123456", "clientId": "lab-management"}

ALICE_ID = uuid.UUID("00000000-0000-0000-0000-b00000000001")
ACME_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
GLOBEX_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")
MEMBER_ALICE_ACME = uuid.UUID("00000000-0000-0000-0000-c00000000001")
MEMBER_CAROL_ACME = uuid.UUID("00000000-0000-0000-0000-c00000000003")
ROLE_ACME_MEMBER = uuid.UUID("00000000-0000-0000-0000-a00000000002")
ROLE_GLOBEX_ADMIN = uuid.UUID("00000000-0000-0000-0000-a00000000003")
DEAD_USER = uuid.UUID("00000" + "000-0000-0000-0000-00000000dead")

MEMBERS_URL = f"/api/v1/tenants/{ACME_ID}/members"

USER_REQUIRED = (
    "id",
    "tenantId",
    "username",
    "email",
    "status",
    "roleIds",
    "createdAt",
    "updatedAt",
)


def _bearer_client() -> APIClient:
    """CT 同款：真实登录拿 accessToken 再挂 Bearer（alice，claim tenant=acme）。"""
    api = APIClient()
    resp = api.post("/api/v1/auth/login", SEED_USER, format="json")
    assert resp.status_code == 200, resp.content
    body: dict[str, Any] = resp.json()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {body['accessToken']}")
    return api


def _create_member(api: APIClient) -> dict[str, Any]:
    """自建成员行（事务回滚保护，无库外残留）。"""
    name = f"ct-m-{uuid.uuid4().hex[:10]}"
    resp = api.post(
        MEMBERS_URL,
        {
            "username": name,
            "email": f"{name}@contract-test.io",
            "password": "dev-password-123",
        },
        format="json",
    )
    assert resp.status_code == 201, resp.content
    return resp.json()


# ---------- M00.F02.I01 GET /tenants/{t}/members ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I01")
def test_members_unauthenticated_401() -> None:
    assert APIClient().get(MEMBERS_URL).status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I01")
def test_members_200_wrapper_required_fields() -> None:
    """CT I10：分页包装 + User 8 键必填；roleIds 数组；不绑定具体 items。"""
    resp = _bearer_client().get(MEMBERS_URL)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert set(body) == {"items", "page", "pageSize", "total"}
    assert body["page"] == 0  # saas 0 基
    assert body["pageSize"] == 20
    for user in body["items"]:
        for key in USER_REQUIRED:
            assert key in user, f"user 缺 {key}"
        assert user["tenantId"] == str(ACME_ID)
        assert isinstance(user["roleIds"], list)


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I01")
def test_members_pagination_zero_based_slice() -> None:
    """分页 0 基切片钉（review focus）：page=0/page=1 返回不同行。"""
    api = _bearer_client()
    first = api.get(MEMBERS_URL, {"page": "0", "pageSize": "1"}).json()
    second = api.get(MEMBERS_URL, {"page": "1", "pageSize": "1"}).json()
    assert first["page"] == 0 and second["page"] == 1
    assert first["total"] == 3  # seed acme: alice/bob/carol 三行
    assert len(first["items"]) == 1 and len(second["items"]) == 1
    assert first["items"][0]["id"] != second["items"][0]["id"]


# ---------- M00.F02.I02 POST /tenants/{t}/members ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I02")
def test_member_create_201_flat_view() -> None:
    """CT I19：创建 → 200/201；扁平 8 键视图（nextjs oracle：无 member/user 嵌套）。"""
    body = _create_member(_bearer_client())
    for key in USER_REQUIRED:
        assert key in body, f"响应缺 {key}"
    assert body["status"] == "active"
    assert body["roleIds"] == []
    assert body["tenantId"] == str(ACME_ID)
    # 扁平视图：无嵌套 member/user 键（9/7 SSOT pivot 后的 nextjs 形状）
    assert "member" not in body and "user" not in body


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I02")
def test_member_create_empty_body_400() -> None:
    """CT I69：空 body → 400 + 信封。"""
    resp = _bearer_client().post(MEMBERS_URL, {}, format="json")
    assert resp.status_code == 400
    body = resp.json()
    assert body["code"] == "BAD_REQUEST"
    assert "message" in body


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I01")
def test_members_status_filter_active_200() -> None:
    """CT ?status=active 过滤面：200 + 分页信封 + 行内 status 全 active。"""
    resp = _bearer_client().get(MEMBERS_URL, {"status": "active"})
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert set(body) == {"items", "page", "pageSize", "total"}
    assert isinstance(body["total"], int)
    for user in body["items"]:
        assert user["status"] == "active"


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I02")
def test_member_create_password_min_length_400() -> None:
    """5.59 D-2：password <8 → 400（rails 镜像同款 size 校验）。"""
    name = f"ct-pw-{uuid.uuid4().hex[:8]}"
    resp = _bearer_client().post(
        MEMBERS_URL,
        {"username": name, "email": f"{name}@x.io", "password": "short7"},
        format="json",
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I02")
def test_member_create_relink_reuses_sys_user_id() -> None:
    """2026-11-05 人裁（重建即复用，nextjs 正典）：删成员后重加同名用户
    → 201 且 sys_user id 不变（username/email 命中即复用）。"""
    api = _bearer_client()
    first = _create_member(api)
    uid = str(uuid.UUID(str(first["id"])))
    resp = api.delete(f"{MEMBERS_URL}/{uid}")
    assert resp.status_code == 204, resp.content
    second = api.post(
        MEMBERS_URL,
        {
            "username": str(first["username"]),
            "email": str(first["email"]),
            "password": "dev-password-456",
        },
        format="json",
    )
    assert second.status_code == 201, second.content
    body = second.json()
    assert body["id"] == uid  # 复用不重建


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I02")
def test_member_create_duplicate_in_tenant_409() -> None:
    """relink CT：在册成员重复 POST 同 username → 409 ALREADY_MEMBER（不 500）。"""
    api = _bearer_client()
    first = _create_member(api)
    resp = api.post(
        MEMBERS_URL,
        {
            "username": str(first["username"]),
            "email": f"dup-{uuid.uuid4().hex[:8]}@x.io",
            "password": "dev-password-123",
        },
        format="json",
    )
    assert resp.status_code == 409
    assert resp.json()["code"] == "ALREADY_MEMBER"


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I02")
def test_member_create_username_email_conflict_409() -> None:
    """nextjs 正典：username/email 分属不同用户 → 409 USER_CONFLICT。"""
    api = _bearer_client()
    a = _create_member(api)
    b = _create_member(api)
    resp = api.post(
        MEMBERS_URL,
        {
            "username": str(a["username"]),
            "email": str(b["email"]),
            "password": "dev-password-123",
        },
        format="json",
    )
    assert resp.status_code == 409
    assert resp.json()["code"] == "USER_CONFLICT"


# ---------- M00.F02.I03 GET /tenants/{t}/members/{userId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I03")
def test_member_detail_200_alice() -> None:
    """CT：详情单对象 8 键；roleIds 经 junction（alice 挂 acme admin 角色）。"""
    resp = _bearer_client().get(f"{MEMBERS_URL}/{ALICE_ID}")
    assert resp.status_code == 200, resp.content
    body = resp.json()
    for key in USER_REQUIRED:
        assert key in body, f"user 缺 {key}"
    assert body["id"] == str(ALICE_ID)
    assert body["username"] == "alice"
    assert body["tenantId"] == str(ACME_ID)
    assert isinstance(body["roleIds"], list)


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I03")
def test_member_detail_dead_404() -> None:
    resp = _bearer_client().get(f"{MEMBERS_URL}/{DEAD_USER}")
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


# ---------- M00.F02.I04 PATCH /tenants/{t}/members/{userId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I04")
def test_member_patch_email_200() -> None:
    """CT：PATCH {email} → 200 + updatedAt 必填（只 email/mobile 面）。"""
    api = _bearer_client()
    member = _create_member(api)
    uid = str(uuid.UUID(str(member["id"])))
    new_email = f"renamed-{uuid.uuid4().hex[:8]}@x.io"
    resp = api.patch(f"{MEMBERS_URL}/{uid}", {"email": new_email}, format="json")
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["updatedAt"] is not None
    assert body["email"] == new_email


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I04")
def test_member_patch_status_body_ignored() -> None:
    """5.13-① 回归钉：PATCH body 带 status:"disabled" → 200 且 status 不变。"""
    api = _bearer_client()
    member = _create_member(api)
    uid = str(uuid.UUID(str(member["id"])))
    resp = api.patch(f"{MEMBERS_URL}/{uid}", {"status": "disabled"}, format="json")
    assert resp.status_code == 200, resp.content
    assert resp.json()["status"] == "active"  # status 不经此端点


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I04")
def test_member_patch_dead_404() -> None:
    resp = _bearer_client().patch(
        f"{MEMBERS_URL}/{DEAD_USER}", {"email": "noop@x.io"}, format="json"
    )
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


# ---------- M00.F02.I08 PATCH /tenants/{t}/members/{userId}/status ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I08")
def test_member_status_suspend_then_reactivate() -> None:
    """CT write-2：status suspended→active 往返 + 双写（rails 家族口径：
    tenant_member.status 与 sys_user.status 同步）。"""
    from entities import models as entities

    api = _bearer_client()
    member = _create_member(api)
    uid = str(uuid.UUID(str(member["id"])))

    resp = api.patch(f"{MEMBERS_URL}/{uid}/status", {"status": "suspended"}, format="json")
    assert resp.status_code == 200, resp.content
    assert resp.json()["status"] == "suspended"
    tm = entities.TenantMember.objects.get(user_id=uid, tenant_id=ACME_ID)
    assert tm.status == 3  # suspended
    assert entities.SysUser.objects.get(id=uid).status == 3  # 双写

    back = api.patch(f"{MEMBERS_URL}/{uid}/status", {"status": "active"}, format="json")
    assert back.status_code == 200
    assert back.json()["status"] == "active"
    tm.refresh_from_db()
    assert tm.status == 1
    assert entities.SysUser.objects.get(id=uid).status == 1


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I08")
def test_member_status_invalid_value_400() -> None:
    """unknown status → 400（rails/nextjs status 白名单）。"""
    api = _bearer_client()
    member = _create_member(api)
    uid = str(uuid.UUID(str(member["id"])))
    resp = api.patch(f"{MEMBERS_URL}/{uid}/status", {"status": "nonsense"}, format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I08")
def test_member_status_dead_404() -> None:
    resp = _bearer_client().patch(
        f"{MEMBERS_URL}/{DEAD_USER}/status", {"status": "active"}, format="json"
    )
    assert resp.status_code == 404


# ---------- M01.F02.I01 PUT /tenants/{t}/members/{userId}/roles ----------


@pytest.mark.django_db
@pytest.mark.fn("M01.F02.I01")
def test_member_assign_roles_put_and_readback() -> None:
    """CT：PUT {roleIds:[...]} → 200；GET 详情回读 roleIds 含所授角色。"""
    api = _bearer_client()
    resp = api.put(
        f"{MEMBERS_URL}/{ALICE_ID}/roles",
        {"roleIds": [str(ROLE_ACME_MEMBER)]},
        format="json",
    )
    assert resp.status_code == 200, resp.content
    detail = api.get(f"{MEMBERS_URL}/{ALICE_ID}").json()
    assert str(ROLE_ACME_MEMBER) in detail["roleIds"]


@pytest.mark.django_db
@pytest.mark.fn("M01.F02.I01")
def test_member_assign_roles_foreign_role_ignored() -> None:
    """rails 正典：非本租户 role id 静默忽略（valid_ids = tenant 内过滤）。"""
    from entities import models as entities

    api = _bearer_client()
    resp = api.put(
        f"{MEMBERS_URL}/{ALICE_ID}/roles",
        {"roleIds": [str(ROLE_GLOBEX_ADMIN)]},
        format="json",
    )
    assert resp.status_code == 200, resp.content
    assert (
        entities.TenantMemberRole.objects.filter(
            member_id=MEMBER_ALICE_ACME, role_id=ROLE_GLOBEX_ADMIN
        ).exists()
        is False
    )


@pytest.mark.django_db
@pytest.mark.fn("M01.F02.I01")
def test_member_assign_roles_invalid_body_400() -> None:
    api = _bearer_client()
    resp = api.put(f"{MEMBERS_URL}/{ALICE_ID}/roles", {"roleIds": "not-a-list"}, format="json")
    assert resp.status_code == 400


@pytest.mark.django_db
@pytest.mark.fn("M01.F02.I01")
def test_member_assign_roles_dead_member_404() -> None:
    resp = _bearer_client().put(f"{MEMBERS_URL}/{DEAD_USER}/roles", {"roleIds": []}, format="json")
    assert resp.status_code == 404


# ---------- M00.F02.I05 DELETE /tenants/{t}/members/{userId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I05")
def test_member_delete_204_junction_cleared_user_kept_then_404() -> None:
    """CT + relink 人裁：删成员 204；junction 清理、sys_user 保留（重建即复用
    前提）；重复删 → 404。"""
    from entities import models as entities

    api = _bearer_client()
    member = _create_member(api)
    uid = str(uuid.UUID(str(member["id"])))
    # 先授角色，验证 junction 被清
    api.put(f"{MEMBERS_URL}/{uid}/roles", {"roleIds": [str(ROLE_ACME_MEMBER)]}, format="json")
    tm = entities.TenantMember.objects.get(user_id=uid, tenant_id=ACME_ID)

    resp = api.delete(f"{MEMBERS_URL}/{uid}")
    assert resp.status_code == 204, resp.content
    assert entities.SysUser.objects.filter(id=uid).exists() is True  # 用户保留
    assert entities.TenantMember.objects.filter(id=tm.id).exists() is False
    assert entities.TenantMemberRole.objects.filter(member_id=tm.id).count() == 0

    repeat = api.delete(f"{MEMBERS_URL}/{uid}")
    assert repeat.status_code == 404


@pytest.mark.django_db
@pytest.mark.fn("M00.F02.I01")
def test_members_tenant_mismatch_403() -> None:
    """越权守卫（rails TenantGuard 镜像）：path tenantId ≠ claim → 403。"""
    resp = _bearer_client().get(f"/api/v1/tenants/{GLOBEX_ID}/members")
    assert resp.status_code == 403
    assert resp.json()["code"] == "FORBIDDEN"
