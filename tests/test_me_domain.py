"""me 域 4 op（M01.F01.I01 whoami / M01.F03.I01 listMyTenants /
M01.F03.I02 switchTenant / M04.F04.I08 getMyMenus）行为单测（切片批 T4）。

契约 SSOT：shared emit openapi + CT tests/me.test.ts / me-tenants.test.ts /
me-switch.test.ts 三文件黑盒仲裁：
- GET /me → 单对象 CurrentUser（id/email/memberships + 可选 currentTenantId），
  membership 行 = TenantMembership 扁平六键（ADR-0032）
- GET /me/tenants → active membership 数组（roleIds 真值链 = tenant_member_role
  ⨝ sys_role，2026-09-12 四方对齐：不按 sys_role.tenant_id 过滤——跨租户域链接
  是合法行，tenant 过滤会吞成 []）
- POST /me/tenants/{t}/switch → 200 SwitchTenantResponse（无状态签发不写库，
  旧 token 语义照 CT me-switch.test.ts：无失效面无 teardown）；非成员/不存在
  tenant 同面 404 NOT_FOUND
- GET /me/menus → Record<appCode, EffectiveMenuNode[]>；**节点字段是 title 非
  name**（家族跨栈映射漂移先例，本测试钉字段名）；授权集 ∪ 祖先闭包建树
  （未授权祖先作容器进树，未授权菜单本身不出现）；根菜单 parent_id = 全零哨兵
  UUID 归一为 null
"""

from __future__ import annotations

import re
import uuid
from typing import Any

import jwt as pyjwt
import pytest
from django.conf import settings as dj_settings
from rest_framework.test import APIClient

from saas_identity_platform_django.auth import Principal

SEED_USER = {"username": "alice", "password": "dev123456", "clientId": "lab-management"}

ALICE_ID = uuid.UUID("00000000-0000-0000-0000-b00000000001")
BOB_ID = uuid.UUID("00000000-0000-0000-0000-b00000000002")
ACME_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
GLOBEX_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")
INITECH_ID = uuid.UUID("00000000-0000-0000-0000-000000000003")
MEMBER_ACME = uuid.UUID("00000000-0000-0000-0000-c00000000001")
MEMBER_GLOBEX = uuid.UUID("00000000-0000-0000-0000-c00000000006")
ROLE_ACME_ADMIN = uuid.UUID("00000000-0000-0000-0000-a00000000001")
ROLE_ACME_MEMBER = uuid.UUID("00000000-0000-0000-0000-a00000000002")
MENU_DASHBOARD = uuid.UUID("00000000-0000-0000-0000-910000000001")
MENU_PROCESS_GRP = uuid.UUID("00000000-0000-0000-0000-910000000003")
MENU_RECEIPTS = uuid.UUID("00000000-0000-0000-0000-910000000008")
ROOT_PARENT_SENTINEL = uuid.UUID("00000000-0000-0000-0000-000000000000")
DEAD_TENANT = uuid.UUID("00000000-0000-0000-0000-00000000dead")

ME_URL = "/api/v1/me"
ME_TENANTS_URL = "/api/v1/me/tenants"
ME_MENUS_URL = "/api/v1/me/menus"

ISO_MS_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")
MEMBERSHIP_KEYS = {"id", "userId", "tenantId", "roleIds", "status", "joinedAt"}
MENU_NODE_KEYS = {"id", "clientId", "parentId", "title", "type", "sortOrder", "children"}


def _bearer_client() -> tuple[APIClient, str]:
    """CT 同款：走真实登录拿 accessToken 再挂 Bearer。alice 首条 active
    membership = acme（currentTenantId）。"""
    api = APIClient()
    resp = api.post("/api/v1/auth/login", SEED_USER, format="json")
    assert resp.status_code == 200, resp.content
    body: dict[str, Any] = resp.json()
    token = str(body["accessToken"])
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return api, token


def _decode(token: str) -> dict[str, Any]:
    claims: dict[str, Any] = pyjwt.decode(
        token,
        dj_settings.JWT_SIGNING_KEY,
        algorithms=["HS256"],
        issuer=dj_settings.JWT_ISSUER,
        audience=dj_settings.JWT_AUDIENCE,
    )
    return claims


def _flatten_nodes(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for node in nodes:
        out.append(node)
        out.extend(_flatten_nodes(node["children"]))
    return out


# ---------- M01.F01.I01 GET /me ----------


@pytest.mark.django_db
@pytest.mark.fn("M01.F01.I01")
def test_me_unauthenticated_401() -> None:
    assert APIClient().get(ME_URL).status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M01.F01.I01")
def test_me_200_current_user_shape() -> None:
    """CT me.test.ts：单对象 CurrentUser，必填 id/email/memberships；membership
    行扁平六键；currentTenantId 取 JWT claim。"""
    api, _ = _bearer_client()
    resp = api.get(ME_URL)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert not isinstance(body, list)
    for key in ("id", "email", "memberships", "currentTenantId"):
        assert key in body, f"缺 {key}"
    assert body["id"] == str(ALICE_ID)
    assert body["email"] == "alice@acme.io"
    assert body["currentTenantId"] == str(ACME_ID)
    memberships = body["memberships"]
    assert isinstance(memberships, list) and len(memberships) == 2
    rows = {row["tenantId"]: row for row in memberships}
    assert set(rows) == {str(ACME_ID), str(GLOBEX_ID)}
    for row in rows.values():
        for key in MEMBERSHIP_KEYS:
            assert key in row, f"membership 行缺 {key}"
        assert row["userId"] == str(ALICE_ID)
        assert row["status"] == "active"
        assert ISO_MS_Z.match(row["joinedAt"]), row["joinedAt"]
    # roleIds 真值链：tenant_member_role ⨝ sys_role（acme=admin / globex 跨域挂 member）
    assert rows[str(ACME_ID)]["roleIds"] == [str(ROLE_ACME_ADMIN)]
    assert rows[str(ACME_ID)]["id"] == str(MEMBER_ACME)
    assert rows[str(GLOBEX_ID)]["roleIds"] == [str(ROLE_ACME_MEMBER)]
    assert rows[str(GLOBEX_ID)]["id"] == str(MEMBER_GLOBEX)


@pytest.mark.django_db
@pytest.mark.fn("M01.F01.I01")
def test_me_unknown_user_404() -> None:
    """nextjs oracle：sub 指向不存在 sys_user 行 → 404 NOT_FOUND（非空 memberships 兜底）。"""
    api = APIClient()
    api.force_authenticate(user=Principal(uuid.uuid4(), None))
    resp = api.get(ME_URL)
    assert resp.status_code == 404
    body = resp.json()
    assert body["code"] == "NOT_FOUND"


@pytest.mark.django_db
@pytest.mark.fn("M01.F01.I01")
def test_me_email_absent_when_null() -> None:
    """email nullable：null → 键省略（oracle `email: user.email ?? undefined`），
    禁空串兜底。"""
    from entities import models as entities

    api = APIClient()
    ghost = entities.SysUser.objects.create(
        username="me-domain-ghost", password="plain:x", email=None, status=1
    )
    api.force_authenticate(user=Principal(ghost.id, None))
    resp = api.get(ME_URL)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert "email" not in body
    assert body["memberships"] == []
    assert "currentTenantId" not in body


# ---------- M01.F03.I01 GET /me/tenants ----------


@pytest.mark.django_db
@pytest.mark.fn("M01.F03.I01")
def test_me_tenants_unauthenticated_401() -> None:
    assert APIClient().get(ME_TENANTS_URL).status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M01.F03.I01")
def test_me_tenants_200_active_membership_array() -> None:
    """CT me-tenants.test.ts：TenantMembership 数组，六键必填；只出 active 行。"""
    api, _ = _bearer_client()
    resp = api.get(ME_TENANTS_URL)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert isinstance(body, list)
    assert {row["tenantId"] for row in body} == {str(ACME_ID), str(GLOBEX_ID)}
    for row in body:
        for key in MEMBERSHIP_KEYS:
            assert key in row, f"成员少了 {key}"
        assert row["status"] == "active"
        assert ISO_MS_Z.match(row["joinedAt"]), row["joinedAt"]
    by_tenant = {row["tenantId"]: row for row in body}
    # roleIds 真值链（四方对齐裁定：不按 sys_role.tenant_id 过滤，跨域链接是合法行）
    assert by_tenant[str(ACME_ID)]["roleIds"] == [str(ROLE_ACME_ADMIN)]
    assert by_tenant[str(GLOBEX_ID)]["roleIds"] == [str(ROLE_ACME_MEMBER)]


@pytest.mark.django_db
@pytest.mark.fn("M01.F03.I01")
def test_me_tenants_invited_membership_excluded() -> None:
    """carol 在 acme 是 invited（status=2）——非 active 不出数组。"""
    from entities import models as entities

    carol = entities.SysUser.objects.filter(username="carol").first()
    assert carol is not None
    invited = entities.TenantMember.objects.filter(user_id=carol.id, status=2).exists()
    assert invited  # 种子前置自检
    api = APIClient()
    api.force_authenticate(user=Principal(carol.id, None))
    resp = api.get(ME_TENANTS_URL)
    assert resp.status_code == 200, resp.content
    assert resp.json() == []


# ---------- M01.F03.I02 POST /me/tenants/{tenantId}/switch ----------


@pytest.mark.django_db
@pytest.mark.fn("M01.F03.I02")
def test_switch_unauthenticated_401() -> None:
    url = f"/api/v1/me/tenants/{ACME_ID}/switch"
    assert APIClient().post(url, format="json").status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M01.F03.I02")
def test_switch_200_new_tenant_scoped_token() -> None:
    """CT me-switch.test.ts：切到所属 tenant → 200 SwitchTenantResponse 四键；
    新 accessToken 的 tenant_id = path tenantId。"""
    api, old_token = _bearer_client()
    resp = api.post(f"/api/v1/me/tenants/{GLOBEX_ID}/switch", format="json")
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert set(body) == {"accessToken", "refreshToken", "expiresAt", "tenantId"}
    assert body["tenantId"] == str(GLOBEX_ID)
    assert isinstance(body["refreshToken"], str) and body["refreshToken"]
    assert ISO_MS_Z.match(body["expiresAt"]), body["expiresAt"]
    claims = _decode(str(body["accessToken"]))
    assert claims["sub"] == str(ALICE_ID)
    assert claims["tenant_id"] == str(GLOBEX_ID)
    # 旧 token 语义照 CT（无状态签发）：旧 token 依旧可用（不失效）
    old_claims = _decode(old_token)
    assert old_claims["tenant_id"] == str(ACME_ID)


@pytest.mark.django_db
@pytest.mark.fn("M01.F03.I02")
def test_switch_stateless_no_db_write() -> None:
    """CT 注释：真后端 switch 是无状态签发（不写库），无 teardown 需求——
    token 对行数不增。"""
    from entities import models as entities

    api, _ = _bearer_client()
    before_access = entities.OauthAccessToken.objects.count()
    before_refresh = entities.OauthRefreshToken.objects.count()
    resp = api.post(f"/api/v1/me/tenants/{GLOBEX_ID}/switch", format="json")
    assert resp.status_code == 200, resp.content
    assert entities.OauthAccessToken.objects.count() == before_access
    assert entities.OauthRefreshToken.objects.count() == before_refresh


@pytest.mark.django_db
@pytest.mark.fn("M01.F03.I02")
def test_switch_nonexistent_and_nonmember_404() -> None:
    """CT：切不存在 tenant → 404 全等；非成员同面（msw/springboot 语义）。"""
    api, _ = _bearer_client()
    for target in (DEAD_TENANT, INITECH_ID):
        resp = api.post(f"/api/v1/me/tenants/{target}/switch", format="json")
        assert resp.status_code == 404, f"{target} 期望 404 实得 {resp.status_code}"
        body = resp.json()
        assert body["code"] == "NOT_FOUND"


# ---------- M04.F04.I08 GET /me/menus ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I08")
def test_my_menus_unauthenticated_401() -> None:
    assert APIClient().get(ME_MENUS_URL).status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I08")
def test_my_menus_grouped_by_app_title_field_pinned() -> None:
    """CT me.test.ts I05：map<appCode, EffectiveMenuNode[]>；节点必填
    id/clientId/title/type/sortOrder/children——**字段是 title 非 name**
    （家族跨栈映射漂移先例，本断言钉字段名）。alice = acme admin（lab 全量 28）
    ∪ globex member（lab 2），erp/crm 未授权 → 不占位。"""
    api, _ = _bearer_client()
    resp = api.get(ME_MENUS_URL)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert isinstance(body, dict)
    assert set(body) == {"lab-management"}
    roots = body["lab-management"]
    assert isinstance(roots, list) and roots
    nodes = _flatten_nodes(roots)
    assert len(nodes) == 28
    for node in nodes:
        for key in MENU_NODE_KEYS:
            assert key in node, f"菜单节点缺 {key}"
        assert "name" not in node, "菜单节点字段是 title 非 name（映射漂移先例）"
        assert node["clientId"] == "lab-management"
        assert node["type"] in ("directory", "menu", "button")
        assert isinstance(node["children"], list)
    dashboard = next(n for n in roots if n["id"] == str(MENU_DASHBOARD))
    assert dashboard["title"] == "仪表盘"
    assert dashboard["parentId"] is None  # 全零哨兵归一 null（msw oracle 形态）
    assert dashboard["type"] == "menu"
    assert dashboard["children"] == []
    # 根 = 仪表盘 + 5 个 group 容器（授权集覆盖 lab 全量 → 6 根）
    assert len(roots) == 6


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I08")
def test_my_menus_ancestor_closure_unauthorized_container() -> None:
    """授权集 ∪ 祖先闭包（aspnetcore MeController 同构）：bob（acme member，仅
    910...001 + 910...008 两菜单）→ 未授权祖先 910...003（实验过程管理 group）
    作容器进树；未授权菜单本身不出现；erp/crm 不占位。"""
    from entities import models as entities

    bob = entities.SysUser.objects.filter(username="bob").first()
    assert bob is not None
    api = APIClient()
    api.force_authenticate(user=Principal(bob.id, None))
    resp = api.get(ME_MENUS_URL)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert set(body) == {"lab-management"}
    roots = body["lab-management"]
    nodes = _flatten_nodes(roots)
    assert len(nodes) == 3  # 仪表盘 + group 容器 + 接样管理
    by_id = {n["id"]: n for n in nodes}
    assert str(MENU_DASHBOARD) in by_id
    grp = by_id[str(MENU_PROCESS_GRP)]
    assert grp["type"] == "directory"
    assert [c["id"] for c in grp["children"]] == [str(MENU_RECEIPTS)]
    receipts = by_id[str(MENU_RECEIPTS)]
    assert receipts["parentId"] == str(MENU_PROCESS_GRP)
    assert receipts["title"] == "接样管理"


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I08")
def test_my_menus_no_membership_empty_map() -> None:
    """无 active membership → 授权集空 → 空 map（合法形状，CT「空 map 也算合法」）。"""
    api = APIClient()
    api.force_authenticate(user=Principal(uuid.uuid4(), None))
    resp = api.get(ME_MENUS_URL)
    assert resp.status_code == 200, resp.content
    assert resp.json() == {}


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I08")
def test_my_menus_disabled_menu_and_client_excluded() -> None:
    """status≠1 的菜单与 client 不进结果（事务回滚，无库外残留行）。"""
    from entities import models as entities

    api, _ = _bearer_client()
    menu = entities.SysMenu.objects.filter(id=MENU_DASHBOARD).first()
    assert menu is not None
    original_status = menu.status
    entities.SysMenu.objects.filter(id=MENU_DASHBOARD).update(status=0)
    resp = api.get(ME_MENUS_URL)
    assert resp.status_code == 200, resp.content
    nodes = _flatten_nodes(resp.json()["lab-management"])
    assert str(MENU_DASHBOARD) not in {n["id"] for n in nodes}
    entities.SysMenu.objects.filter(id=MENU_DASHBOARD).update(status=original_status)
