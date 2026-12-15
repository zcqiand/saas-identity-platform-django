"""client_menus 域 7 op（切片批 T7）行为单测。

契约 SSOT：shared emit openapi client-menus.tsp + CT tests/client-menus-write.test.ts
黑盒仲裁（live 四方比对 django 参与面）：
- GET /clients/{c}/menus → 200 扁平 Menu[]（clientId 寻址=oauth_client.client_id
  字符串列 / UUID id 双形态，oracle resolveClientRow 镜像）；未知 client → 404
- POST → 200/201 + SysMenu 12 键；title min2/max64；type 别名归一 smallint
  （directory=1/menu=2/其余 button=3）；缺 title → 400
- GET {menuId} → 200 + id 回带；DEAD id → 404 NOT_FOUND 信封
- PATCH {name}（pre-pivot 键，zod strip）→ 200 原样返回；{title} → 200 生效
- PUT {menuId}/reorder {orderedMenuIds} → 200 + Menu[]；按下标写 sortOrder
- PATCH {menuId}/parent {parentId|null} → 200 + parentId 回带；null → 顶级
- DELETE → 204；重复删 → 404
"""

from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient

SEED_USER = {"username": "alice", "password": "dev123456", "clientId": "lab-management"}

LAB_MANAGEMENT = "lab-management"
DEAD_ID = "00000000-0000-0000-0000-00000000dead"

MENUS_URL = f"/api/v1/clients/{LAB_MANAGEMENT}/menus"

MENU_REQUIRED_KEYS = (
    "id",
    "clientId",
    "title",
    "type",
    "sortOrder",
    "status",
    "createdAt",
)


def _bearer_client() -> APIClient:
    """CT 同款：真实登录拿 accessToken 再挂 Bearer（alice）。"""
    api = APIClient()
    resp = api.post("/api/v1/auth/login", SEED_USER, format="json")
    assert resp.status_code == 200, resp.content
    body: dict[str, object] = resp.json()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {body['accessToken']}")
    return api


def _create_menu(api: APIClient, **extra: object) -> dict[str, object]:
    """CT I51 同款 payload（title 必填，type=menu）。"""
    code = f"ct-menu-{uuid.uuid4().hex[:10]}"
    payload: dict[str, object] = {"title": f"contract-test {code}", "type": "menu"}
    payload.update(extra)
    resp = api.post(MENUS_URL, payload, format="json")
    assert resp.status_code in (200, 201), resp.content
    return resp.json()


def _cleanup_menu(api: APIClient, menu_id: object) -> None:
    api.delete(f"{MENUS_URL}/{menu_id}")


# ---------- M04.F04.I01 GET /clients/{c}/menus ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I01")
def test_menus_unauthenticated_401() -> None:
    assert APIClient().get(MENUS_URL).status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I01")
def test_menus_200_flat_array_required_keys() -> None:
    """CT I50：扁平数组（非分页包装）；seed lab-management 菜单 >= 5；
    行 SSOT SysMenu required 键（parentId null/省略分叉不进 required 断言）。"""
    resp = _bearer_client().get(MENUS_URL)
    assert resp.status_code == 200, resp.content
    items = resp.json()
    assert isinstance(items, list)
    assert len(items) >= 5  # seed lab-management 下菜单不少（V016 数十条）
    for key in MENU_REQUIRED_KEYS:
        assert key in items[0], f"menu 行缺 {key}"
    assert items[0]["type"] in ("directory", "menu", "button")


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I01")
def test_menus_unknown_client_404() -> None:
    """oracle resolveClientRow miss → 404 App not found（非空列表兜底）。"""
    resp = _bearer_client().get("/api/v1/clients/no-such-app/menus")
    assert resp.status_code == 404
    body = resp.json()
    assert body["code"] == "NOT_FOUND"


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I01")
def test_menus_client_addressable_by_uuid_id() -> None:
    """menus list 可用 oauth_client.id UUID 形态寻址（oracle resolveClientRow 双形态）。"""
    resp = _bearer_client().get("/api/v1/clients/11111111-1111-1111-1111-111111111111/menus")
    assert resp.status_code == 200, resp.content
    assert isinstance(resp.json(), list)


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I01")
def test_menus_client_addressable_by_32hex_code() -> None:
    """oracle resolveClientRow UUID_RE 是 8-4-4-4-12 连字符正则（review round 1
    Minor #3）：非规范形态（32 位无连字符 hex）一律走 client_id 列——uuid.UUID
    会误吞 32 hex，须按正则分派。"""
    api = _bearer_client()
    code = uuid.uuid4().hex  # 32 位无连字符 hex：uuid.UUID 可解析、正则不匹配
    created = api.post(
        "/api/v1/admin/clients",
        {
            "clientId": code,
            "clientName": f"contract-test {code}",
            "clientSecret": "ct-secret",
            "grantTypes": "authorization_code",
            "redirectUris": "http://localhost:5201/callback",
        },
        format="json",
    )
    assert created.status_code in (200, 201), created.content
    resp = api.get(f"/api/v1/clients/{code}/menus")
    assert resp.status_code == 200, resp.content
    assert isinstance(resp.json(), list)


# ---------- M04.F04.I02 POST /clients/{c}/menus ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I02")
def test_menu_create_200_full_shape() -> None:
    """CT I51：创 menu → 200/201 + SysMenu required 键；新菜单默认 active(1)。"""
    api = _bearer_client()
    row = _create_menu(api)
    for key in MENU_REQUIRED_KEYS:
        assert key in row, f"menu 行缺 {key}"
    assert row["type"] == "menu"
    assert row["status"] == 1
    assert row["clientId"] == LAB_MANAGEMENT
    assert row["sortOrder"] == 0
    _cleanup_menu(api, row["id"])


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I02")
def test_menu_create_type_directory_mapping() -> None:
    """type 别名归一：directory → smallint 1 → 回读 "directory"。"""
    api = _bearer_client()
    row = _create_menu(api, type="directory")
    assert row["type"] == "directory"
    _cleanup_menu(api, row["id"])


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I02")
def test_menu_create_missing_title_400() -> None:
    """oracle zod title min2 → 缺/过短 → 400 信封。"""
    api = _bearer_client()
    resp = api.post(MENUS_URL, {"type": "menu"}, format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"
    resp2 = api.post(MENUS_URL, {"title": "x", "type": "menu"}, format="json")
    assert resp2.status_code == 400
    assert resp2.json()["code"] == "BAD_REQUEST"


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I02")
def test_menu_create_non_dict_body_400() -> None:
    resp = _bearer_client().post(MENUS_URL, [1, 2], format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


# ---------- M04.F04.I03 GET /clients/{c}/menus/{menuId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I03")
def test_menu_detail_200_id_echo() -> None:
    """CT I52：取自建 menu → 200 + id 回带。"""
    api = _bearer_client()
    row = _create_menu(api)
    resp = api.get(f"{MENUS_URL}/{row['id']}")
    assert resp.status_code == 200, resp.content
    assert resp.json()["id"] == row["id"]
    _cleanup_menu(api, row["id"])


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I03")
def test_menu_detail_dead_404_envelope() -> None:
    """CT I52/I66：不存在 id → 404 + {code,message} 信封。"""
    resp = _bearer_client().get(f"{MENUS_URL}/{DEAD_ID}")
    assert resp.status_code == 404
    body = resp.json()
    assert body["code"] == "NOT_FOUND"
    assert "message" in body


# ---------- M04.F04.I04 PATCH /clients/{c}/menus/{menuId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I04")
def test_menu_patch_title_200() -> None:
    """改 title → 200 + title 生效；updatedAt/sortOrder 迹象在位（CT I53）。"""
    api = _bearer_client()
    row = _create_menu(api)
    renamed = f"renamed-{uuid.uuid4().hex[:8]}"
    resp = api.patch(f"{MENUS_URL}/{row['id']}", {"title": renamed}, format="json")
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["title"] == renamed
    assert body["sortOrder"] is not None
    _cleanup_menu(api, row["id"])


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I04")
def test_menu_patch_name_key_stripped_returns_existing() -> None:
    """CT I53 发 {name}（pre-pivot 键）→ oracle zod strip → 空 patch 原样返回 200。"""
    api = _bearer_client()
    row = _create_menu(api)
    resp = api.patch(
        f"{MENUS_URL}/{row['id']}", {"name": f"renamed-{uuid.uuid4().hex[:8]}"}, format="json"
    )
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["id"] == row["id"]
    assert body["title"] == row["title"]
    assert body["sortOrder"] is not None
    _cleanup_menu(api, row["id"])


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I04")
def test_menu_patch_dead_404() -> None:
    resp = _bearer_client().patch(f"{MENUS_URL}/{DEAD_ID}", {"title": "noop-x"}, format="json")
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I04")
def test_menu_patch_non_dict_body_400() -> None:
    api = _bearer_client()
    row = _create_menu(api)
    resp = api.patch(f"{MENUS_URL}/{row['id']}", "not-a-dict", format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"
    _cleanup_menu(api, row["id"])


# ---------- M04.F04.I06 PUT /clients/{c}/menus/{menuId}/reorder ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I06")
def test_reorder_200_sets_sort_order_by_index() -> None:
    """CT I55：PUT reorder {orderedMenuIds:[b,a]} → 200 + Menu[]；B 提到 A 前。"""
    api = _bearer_client()
    a = _create_menu(api)
    b = _create_menu(api)
    resp = api.put(
        f"{MENUS_URL}/{b['id']}/reorder",
        {"orderedMenuIds": [b["id"], a["id"]]},
        format="json",
    )
    assert resp.status_code == 200, resp.content
    items = resp.json()
    assert isinstance(items, list)
    orders = {row["id"]: row["sortOrder"] for row in items}
    assert orders[b["id"]] == 0
    assert orders[a["id"]] == 1
    _cleanup_menu(api, a["id"])
    _cleanup_menu(api, b["id"])


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I04")
def test_menu_patch_status_invalid_int_400() -> None:
    """oracle status zod union 只收 0|1|active|disabled（review round 1 Minor #2）：
    越界 int 透传非法 → 400。"""
    api = _bearer_client()
    menu = _create_menu(api)
    resp = api.patch(f"{MENUS_URL}/{menu['id']}", {"status": 7}, format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"
    _cleanup_menu(api, menu["id"])


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I06")
def test_reorder_status_text_alias() -> None:
    """oracle reorder route statusFromSmallint：items[*].status 出 active/disabled 别名
    （与 parent 同族，review round 1 Important #1）。"""
    api = _bearer_client()
    a = _create_menu(api)
    resp = api.put(f"{MENUS_URL}/{a['id']}/reorder", {"orderedMenuIds": [a["id"]]}, format="json")
    assert resp.status_code == 200, resp.content
    items = resp.json()
    assert isinstance(items, list) and items
    assert all(row["status"] in ("active", "disabled") for row in items)
    _cleanup_menu(api, a["id"])


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I06")
def test_reorder_missing_body_400() -> None:
    """契约 ReorderSysMenuRequest.orderedMenuIds 必填 → 400。"""
    api = _bearer_client()
    resp = api.put(f"{MENUS_URL}/{DEAD_ID}/reorder", {}, format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I06")
def test_reorder_non_list_ids_400() -> None:
    api = _bearer_client()
    resp = api.put(f"{MENUS_URL}/{DEAD_ID}/reorder", {"orderedMenuIds": "x"}, format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


# ---------- M04.F04.I07 PATCH /clients/{c}/menus/{menuId}/parent ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I07")
def test_move_parent_200_parent_id_echo() -> None:
    """CT I56：B 挂到 A 下 → 200 + parentId 回带；还原顶级（parentId null）→ 200。"""
    api = _bearer_client()
    a = _create_menu(api)
    b = _create_menu(api)
    resp = api.patch(f"{MENUS_URL}/{b['id']}/parent", {"parentId": a["id"]}, format="json")
    assert resp.status_code == 200, resp.content
    assert resp.json()["parentId"] == a["id"]
    back = api.patch(f"{MENUS_URL}/{b['id']}/parent", {"parentId": None}, format="json")
    assert back.status_code == 200, back.content
    _cleanup_menu(api, a["id"])
    _cleanup_menu(api, b["id"])


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I07")
def test_move_parent_unknown_menu_404() -> None:
    api = _bearer_client()
    resp = api.patch(f"{MENUS_URL}/{DEAD_ID}/parent", {"parentId": None}, format="json")
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


# ---------- M04.F04.I05 DELETE /clients/{c}/menus/{menuId} ----------


@pytest.mark.django_db
@pytest.mark.fn("M04.F04.I05")
def test_menu_delete_204_then_repeat_404() -> None:
    """CT I54：删 → 204/200；重复删 → 404（幂等）。"""
    api = _bearer_client()
    row = _create_menu(api)
    first = api.delete(f"{MENUS_URL}/{row['id']}")
    assert first.status_code in (200, 204), first.content
    second = api.delete(f"{MENUS_URL}/{row['id']}")
    assert second.status_code == 404
