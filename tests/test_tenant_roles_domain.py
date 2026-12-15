"""tenant-roles / tenant-role-menus 域 8 op（切片批 T5）行为单测。

契约 SSOT：shared emit openapi + CT tests/tenant-roles-read.test.ts /
tenant-roles-write.test.ts / tenant-role-menus-write.test.ts 三文件黑盒仲裁：
- GET /tenants/{t}/roles → 分页包装 {items, page, pageSize, total}（saas 0 基，
  review focus 钉分页形状）；Role 必填 id/tenantId/clientId/roleCode/roleName/
  isPreset/status/createdAt/updatedAt（9/7 SSOT pivot，permissionIds 已废弃）
- POST /tenants/{t}/roles → 200/201 + Role；缺必填 → 400 {code,message} 信封
- PATCH → 200 + updatedAt；不存在 id → 404 NOT_FOUND
- DELETE → 204 + 级联清理 sys_role_menu / tenant_member_role（rails 正典：
  junction 无 DB 级 cascade，手写清理）；重复删 → 404
- GET/PUT/DELETE /tenants/{t}/roles/{r}/menus → RoleMenuGrant {roleId, tenantId,
  menuIds, updatedAt}；PUT 整批替换（事务差量镜像 rails replace_grants）；未知
  menuId → 400 MENU_NOT_FOUND（2026-12-08 人裁②，nextjs 正典前置校验）；清空
  204 幂等
- 越权守卫：path tenantId ≠ JWT tenant_id claim → 403 FORBIDDEN（rails
  TenantGuard.verify_path_tenant! 镜像）
"""

from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient

SEED_USER = {"username": "alice", "password": "dev123456", "clientId": "lab-management"}

ACME_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
GLOBEX_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")
ROLE_ACME_ADMIN = uuid.UUID("00000000-0000-0000-0000-a00000000001")
ROLE_ACME_MEMBER = uuid.UUID("00000000-0000-0000-0000-a00000000002")
ROLE_GLOBEX_ADMIN = uuid.UUID("00000000-0000-0000-0000-a00000000003")
MENU_DASHBOARD = uuid.UUID("00000000-0000-0000-0000-910000000001")
MENU_RECEIPTS = uuid.UUID("00000000-0000-0000-0000-910000000008")
DEAD_ROLE = uuid.UUID("00000000-0000-0000-0000-00000000dead")
MEMBER_ALICE_ACME = uuid.UUID("00000000-0000-0000-0000-c00000000001")
UNKNOWN_MENU = uuid.UUID("00000000-0000-0000-0000-9ffffffffff9")

ROLES_URL = f"/api/v1/tenants/{ACME_ID}/roles"
ADMIN_MENUS_URL = f"{ROLES_URL}/{ROLE_ACME_ADMIN}/menus"

ROLE_REQUIRED = (
    "id",
    "tenantId",
    "clientId",
    "roleCode",
    "roleName",
    "isPreset",
    "status",
    "createdAt",
    "updatedAt",
)
GRANT_KEYS = {"roleId", "tenantId", "menuIds", "updatedAt"}


def _bearer_client() -> APIClient:
    """CT 同款：真实登录拿 accessToken 再挂 Bearer（alice，tenant claim=acme）。"""
    api = APIClient()
    resp = api.post("/api/v1/auth/login", SEED_USER, format="json")
    assert resp.status_code == 200, resp.content
    body: dict[str, object] = resp.json()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {body['accessToken']}")
    return api


# ---------- M00.F03.I01 GET /tenants/{t}/roles ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F03.I01")
def test_roles_unauthenticated_401() -> None:
    assert APIClient().get(ROLES_URL).status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M00.F03.I01")
def test_roles_200_wrapper_required_fields() -> None:
    """CT I07：分页包装 + Role 必填字段（不绑定具体 items 顺序，形状仲裁）。"""
    resp = _bearer_client().get(ROLES_URL)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert set(body) == {"items", "page", "pageSize", "total"}
    assert body["page"] == 0  # saas 家族 0 基（review focus）
    assert body["pageSize"] == 20
    items = body["items"]
    assert isinstance(items, list) and items
    for role in items:
        for key in ROLE_REQUIRED:
            assert key in role, f"role 缺 {key}"
        assert role["tenantId"] == str(ACME_ID)
        assert isinstance(role["isPreset"], bool)
        assert isinstance(role["status"], int)


@pytest.mark.django_db
@pytest.mark.fn("M00.F03.I01")
def test_roles_pagination_zero_based_slice() -> None:
    """分页 0 基切片钉（review focus）：page=0 第一行、page=1 下一行（非 1 基）。"""
    api = _bearer_client()
    first = api.get(ROLES_URL, {"page": "0", "pageSize": "1"}).json()
    second = api.get(ROLES_URL, {"page": "1", "pageSize": "1"}).json()
    assert len(first["items"]) == 1 and len(second["items"]) == 1
    assert first["page"] == 0 and second["page"] == 1
    assert first["total"] >= 2
    assert first["items"][0]["id"] == str(ROLE_ACME_ADMIN)  # created_at asc, id asc
    assert second["items"][0]["id"] == str(ROLE_ACME_MEMBER)
    assert first["items"][0]["id"] != second["items"][0]["id"]


@pytest.mark.django_db
@pytest.mark.fn("M00.F03.I01")
def test_roles_tenant_mismatch_403() -> None:
    """越权守卫（rails TenantGuard 镜像）：path tenantId ≠ claim → 403 FORBIDDEN。"""
    resp = _bearer_client().get(f"/api/v1/tenants/{GLOBEX_ID}/roles")
    assert resp.status_code == 403
    assert resp.json()["code"] == "FORBIDDEN"


# ---------- M00.F03.I02 POST /tenants/{t}/roles ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F03.I02")
def test_role_create_200_fields() -> None:
    """CT I34：创 role → 200/201 + id/tenantId/roleCode/roleName 必填。"""
    code = f"ct-role-{uuid.uuid4().hex[:8]}"
    resp = _bearer_client().post(
        ROLES_URL,
        {"clientId": "lab-management", "roleCode": code, "roleName": f"contract-test {code}"},
        format="json",
    )
    assert resp.status_code in (200, 201), resp.content
    body = resp.json()
    for key in ("id", "tenantId", "roleCode", "roleName"):
        assert body[key] is not None, f"role 行缺 {key}"
    assert body["roleCode"] == code
    assert body["tenantId"] == str(ACME_ID)
    assert body["isPreset"] is False
    assert body["status"] == 1


@pytest.mark.django_db
@pytest.mark.fn("M00.F03.I02")
def test_role_create_missing_fields_400() -> None:
    """CT I67：空 body → 400 + ErrorResponse 信封 {code,message}。"""
    resp = _bearer_client().post(ROLES_URL, {}, format="json")
    assert resp.status_code == 400
    body = resp.json()
    assert body["code"] == "BAD_REQUEST"
    assert "message" in body


# ---------- M00.F03.I03 GET /tenants/{t}/roles/{roleId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F03.I03")
def test_role_detail_200() -> None:
    """CT I08：单对象 Role，必填字段齐全，id 与查询参数一致。"""
    resp = _bearer_client().get(f"{ROLES_URL}/{ROLE_ACME_ADMIN}")
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert not isinstance(body, list)
    for key in ROLE_REQUIRED:
        assert key in body, f"role 缺 {key}"
    assert body["id"] == str(ROLE_ACME_ADMIN)
    assert body["roleCode"] == "admin"


@pytest.mark.django_db
@pytest.mark.fn("M00.F03.I03")
def test_role_detail_dead_id_404() -> None:
    resp = _bearer_client().get(f"{ROLES_URL}/{DEAD_ROLE}")
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


@pytest.mark.django_db
@pytest.mark.fn("M00.F03.I03")
def test_role_detail_cross_tenant_404() -> None:
    """跨租户角色不泄露（rails locate_role：tenant 不匹配 → 404 非 200）。"""
    resp = _bearer_client().get(f"{ROLES_URL}/{ROLE_GLOBEX_ADMIN}")
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


# ---------- M00.F03.I04 PATCH /tenants/{t}/roles/{roleId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F03.I04")
def test_role_patch_role_name_200() -> None:
    """CT I35：改 roleName → 200 + updatedAt 必填。"""
    api = _bearer_client()
    code = f"ct-patch-{uuid.uuid4().hex[:8]}"
    created = api.post(
        ROLES_URL,
        {"clientId": "lab-management", "roleCode": code, "roleName": "before"},
        format="json",
    ).json()
    resp = api.patch(f"{ROLES_URL}/{created['id']}", {"roleName": f"renamed-{code}"}, format="json")
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["updatedAt"] is not None
    assert body["roleName"] == f"renamed-{code}"
    # 不动 roleCode（契约：只 roleName/description[/status]）
    assert body["roleCode"] == code


@pytest.mark.django_db
@pytest.mark.fn("M00.F03.I04")
def test_role_patch_dead_id_404() -> None:
    """CT I35/I68：不存在 id → 404（信封 {code,message}）。"""
    resp = _bearer_client().patch(f"{ROLES_URL}/{DEAD_ROLE}", {"roleName": "noop"}, format="json")
    assert resp.status_code == 404
    body = resp.json()
    assert body["code"] == "NOT_FOUND"
    assert "message" in body


# ---------- M00.F03.I05 DELETE /tenants/{t}/roles/{roleId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F03.I05")
def test_role_delete_204_cascades_junctions_then_404() -> None:
    """CT I37：删 → 204 + 重复删 → 404（幂等）；rails 正典：junction 无 DB 级
    cascade，删 role 先清 sys_role_menu / tenant_member_role。"""
    from entities import models as entities

    api = _bearer_client()
    code = f"ct-del-{uuid.uuid4().hex[:8]}"
    role_id = uuid.UUID(
        str(
            api.post(
                ROLES_URL,
                {"clientId": "lab-management", "roleCode": code, "roleName": "to-delete"},
                format="json",
            ).json()["id"]
        )
    )
    entities.SysRoleMenu.objects.create(role_id=role_id, menu_id=MENU_DASHBOARD)
    entities.TenantMemberRole.objects.create(member_id=MEMBER_ALICE_ACME, role_id=role_id)

    first = api.delete(f"{ROLES_URL}/{role_id}")
    assert first.status_code == 204, first.content
    assert entities.SysRoleMenu.objects.filter(role_id=role_id).count() == 0
    assert entities.TenantMemberRole.objects.filter(role_id=role_id).count() == 0
    assert entities.SysRole.objects.filter(id=role_id).exists() is False

    second = api.delete(f"{ROLES_URL}/{role_id}")
    assert second.status_code == 404


# ---------- M00.F04.I02 GET /tenants/{t}/roles/{roleId}/menus ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F04.I02")
def test_role_menus_get_200_grant_shape() -> None:
    """CT I09：单对象 RoleMenuGrant（roleId/tenantId/menuIds/updatedAt 必填）。"""
    resp = _bearer_client().get(ADMIN_MENUS_URL)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert not isinstance(body, list)
    assert set(body) >= GRANT_KEYS
    assert body["roleId"] == str(ROLE_ACME_ADMIN)
    assert body["tenantId"] == str(ACME_ID)
    assert isinstance(body["menuIds"], list) and body["menuIds"]
    assert str(MENU_DASHBOARD) in body["menuIds"]


@pytest.mark.django_db
@pytest.mark.fn("M00.F04.I02")
def test_role_menus_get_dead_role_404() -> None:
    resp = _bearer_client().get(f"{ROLES_URL}/{DEAD_ROLE}/menus")
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


# ---------- M00.F04.I03 PUT /tenants/{t}/roles/{roleId}/menus ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F04.I03")
def test_role_menus_put_200_replace_and_readback() -> None:
    """CT I20：整批设置 → 200 + roleId/tenantId/menuIds/updatedAt；GET 回读一致。"""
    api = _bearer_client()
    target = [str(MENU_DASHBOARD), str(MENU_RECEIPTS)]
    resp = api.put(ADMIN_MENUS_URL, {"menuIds": target}, format="json")
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["roleId"] == str(ROLE_ACME_ADMIN)
    assert body["tenantId"] == str(ACME_ID)
    assert sorted(body["menuIds"]) == sorted(target)
    assert body["updatedAt"] is not None
    readback = api.get(ADMIN_MENUS_URL).json()
    assert sorted(readback["menuIds"]) == sorted(target)


@pytest.mark.django_db
@pytest.mark.fn("M00.F04.I03")
def test_role_menus_put_unknown_menu_400() -> None:
    """2026-12-08 人裁②：UUID 形状合法但 sys_menu 无行 → 400（不裸 500）。"""
    resp = _bearer_client().put(ADMIN_MENUS_URL, {"menuIds": [str(UNKNOWN_MENU)]}, format="json")
    assert resp.status_code == 400, resp.content
    assert resp.json()["code"] == "MENU_NOT_FOUND"
    # 校验拒绝未落写（grant 终态不受污染）
    from entities import models as entities

    assert (
        entities.SysRoleMenu.objects.filter(role_id=ROLE_ACME_ADMIN, menu_id=UNKNOWN_MENU).exists()
        is False
    )


@pytest.mark.django_db
@pytest.mark.fn("M00.F04.I03")
def test_role_menus_put_invalid_body_400() -> None:
    resp = _bearer_client().put(ADMIN_MENUS_URL, {"menuIds": "not-a-list"}, format="json")
    assert resp.status_code == 400


@pytest.mark.django_db
@pytest.mark.fn("M00.F04.I03")
def test_role_menus_put_dead_role_404() -> None:
    resp = _bearer_client().put(f"{ROLES_URL}/{DEAD_ROLE}/menus", {"menuIds": []}, format="json")
    assert resp.status_code == 404


# ---------- M00.F04.I04 DELETE /tenants/{t}/roles/{roleId}/menus ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F04.I04")
def test_role_menus_clear_204_idempotent() -> None:
    """CT I38：清空 → 204/200 + 重复 clear 不 5xx；清空后 GET menuIds 空。"""
    api = _bearer_client()
    first = api.delete(ADMIN_MENUS_URL)
    assert first.status_code == 204, first.content
    second = api.delete(ADMIN_MENUS_URL)
    assert second.status_code < 500  # 幂等（清空再删不炸）
    assert api.get(ADMIN_MENUS_URL).json()["menuIds"] == []


@pytest.mark.django_db
@pytest.mark.fn("M00.F03.I02")
def test_role_create_non_dict_body_400() -> None:
    """fix round 1 I-1：非 dict JSON body（数组）→ 400 信封非 500。"""
    resp = _bearer_client().post(ROLES_URL, [1, 2], format="json")
    assert resp.status_code == 400
    body = resp.json()
    assert body["code"] == "BAD_REQUEST"
    assert "message" in body


@pytest.mark.django_db
@pytest.mark.fn("M00.F03.I04")
def test_role_patch_non_dict_body_400() -> None:
    """fix round 1 I-1：非 dict JSON body（字符串）→ 400 信封非 500。"""
    resp = _bearer_client().patch(f"{ROLES_URL}/{ROLE_ACME_ADMIN}", "not-a-dict", format="json")
    assert resp.status_code == 400
    body = resp.json()
    assert body["code"] == "BAD_REQUEST"


@pytest.mark.django_db
@pytest.mark.fn("M00.F04.I04")
def test_role_menus_delete_dead_role_204() -> None:
    """fix round 1 M-1：DELETE 幂等正典（nextjs/rails 双无条件 204）——死角色也 204。"""
    resp = _bearer_client().delete(f"{ROLES_URL}/{DEAD_ROLE}/menus")
    assert resp.status_code == 204, resp.content
