"""M00.F01 租户维护首切片（REQ-2026-028，T-4）——I01/I02/I03 行为单测。

契约 SSOT：shared emit openapi（docs/design/design-codegen.md）。
鉴权语义：CT 仲裁 admin-tenants.test.ts——dev 模式 /admin/** authenticated 即可，
缺失/无效凭证 401（AC-5）；角色 403 不在本切片（AC-6 澄清修正）。
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from rest_framework.test import APIClient

LIST_URL = "/api/v1/admin/tenants"
ALICE_ID = uuid.UUID("00000000-0000-0000-0000-b00000000001")
TENANT_FIELDS = {"id", "tenantKey", "name", "status", "createdAt", "updatedAt"}


def principal() -> SimpleNamespace:
    """force_authenticate 最小主体（属性面与 auth.Principal 对齐）。"""
    return SimpleNamespace(is_authenticated=True, id=ALICE_ID, tenant_id=None)


def client() -> APIClient:
    c = APIClient()
    c.force_authenticate(user=principal())
    return c


# ---------- I01 租户列表 ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I01")
def test_list_unauthenticated_401() -> None:
    resp = APIClient().get(LIST_URL)
    assert resp.status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I01")
def test_list_invalid_token_401() -> None:
    resp = APIClient().get(LIST_URL, HTTP_AUTHORIZATION="Bearer not-a-jwt")
    assert resp.status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I01")
def test_list_200_wrapper_zero_based() -> None:
    from tenants.models import Tenant

    resp = client().get(LIST_URL)
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"items", "page", "pageSize", "total"}
    assert body["page"] == 0  # saas 家族 0 基（Spring Data Pageable 语义）
    assert body["pageSize"] == 20
    assert body["total"] == Tenant.objects.count()
    created = [it["createdAt"] for it in body["items"]]
    assert created == sorted(created, reverse=True)  # created_at DESC
    first = body["items"][0]
    assert set(first) == TENANT_FIELDS
    assert first["status"] in ("active", "suspended")


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I01")
def test_list_page_size_explicit() -> None:
    resp = client().get(LIST_URL, {"page": "1", "pageSize": "2"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["page"] == 1
    assert body["pageSize"] == 2
    assert len(body["items"]) <= 2


# ---------- I02 创建租户 ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I02")
def test_create_unauthenticated_401() -> None:
    resp = APIClient().post(LIST_URL, {"tenantKey": "x", "name": "x"}, format="json")
    assert resp.status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I02")
def test_create_200_active_with_family_side_effects() -> None:
    from tenants.models import Tenant, TenantApplication, TenantMember

    payload = {"tenantKey": "dj-slice-t1", "name": "Django 切片租户"}
    resp = client().post(LIST_URL, payload, format="json")
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert set(body) == TENANT_FIELDS
    assert body["tenantKey"] == "dj-slice-t1"
    assert body["status"] == "active"  # 契约缺省 active；DB smallint 1
    row = Tenant.objects.get(tenant_key="dj-slice-t1")
    assert row.status == 1
    # 家族副作用（2026-09-12 用户裁定）：建租户者入成员表 + 默认订阅 lab-management
    assert TenantMember.objects.filter(tenant_id=row.id, user_id=ALICE_ID, status=1).exists()
    assert TenantApplication.objects.filter(
        tenant_id=row.id, client_id="lab-management", status=1
    ).exists()


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I02")
def test_create_conflict_409() -> None:
    c = client()
    payload = {"tenantKey": "dj-slice-dup", "name": "重复键租户"}
    assert c.post(LIST_URL, payload, format="json").status_code == 200
    resp = c.post(LIST_URL, payload, format="json")
    assert resp.status_code == 409
    assert resp.json()["code"] == "CONFLICT"


# ---------- I03 租户详情 ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I03")
def test_detail_200_seed_row() -> None:
    from tenants.models import Tenant

    seed = Tenant.objects.order_by("created_at").first()
    assert seed is not None
    resp = client().get(f"{LIST_URL}/{seed.id}")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == TENANT_FIELDS
    assert body["id"] == str(seed.id)
    assert body["tenantKey"] == seed.tenant_key


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I03")
def test_detail_404_unknown_id() -> None:
    resp = client().get(f"{LIST_URL}/{uuid.uuid4()}")
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


# ---------- 两态正典（2026-12-05 人裁批：DB smallint 1=active / 0=suspended，弃 1/2 制） ----------


@pytest.mark.fn("M00.F01.I01")
def test_status_mapping_two_state_canonical() -> None:
    from tenants.serializers import STATUS_TO_SMALLINT, status_from_smallint

    assert STATUS_TO_SMALLINT == {"active": 1, "suspended": 0}
    assert status_from_smallint(1) == "active"
    assert status_from_smallint(0) == "suspended"


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I01")
def test_list_reads_two_state_suspended() -> None:
    """构造行承载（status=0 直建），不依赖重浇：DB 0 读回 suspended。"""
    from tenants.models import Tenant

    Tenant.objects.create(tenant_key="dj-two-state-susp", name="两态停用租户", status=0)
    resp = client().get(LIST_URL)
    assert resp.status_code == 200
    row = next(it for it in resp.json()["items"] if it["tenantKey"] == "dj-two-state-susp")
    assert row["status"] == "suspended"  # DB 0 → suspended（弃 1/2 制的 ==2 判）


# ---------- I04 更新租户（nextjs oracle [id]/route.ts PATCH 全镜像，切片批 T8 收链） ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I04")
def test_patch_unauthenticated_401() -> None:
    resp = APIClient().patch(f"{LIST_URL}/{uuid.uuid4()}", {}, format="json")
    assert resp.status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I04")
def test_patch_name_200_updated_at_bumped() -> None:
    from tenants.models import Tenant

    assert client().post(LIST_URL, {"tenantKey": "dj-patch-a", "name": "改名前"}, format="json")
    row = Tenant.objects.get(tenant_key="dj-patch-a")
    before = client().get(f"{LIST_URL}/{row.id}").json()["updatedAt"]
    resp = client().patch(f"{LIST_URL}/{row.id}", {"name": "改名后"}, format="json")
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert set(body) == TENANT_FIELDS
    assert body["name"] == "改名后"
    assert body["status"] == "active"  # 未提供 status 保持原值
    assert body["updatedAt"] != before  # oracle: updatedAt 必填且刷新（CT I32 断言面）


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I04")
def test_patch_status_two_state_roundtrip() -> None:
    from tenants.models import Tenant

    assert client().post(LIST_URL, {"tenantKey": "dj-patch-s", "name": "状态往返"}, format="json")
    row = Tenant.objects.get(tenant_key="dj-patch-s")
    url = f"{LIST_URL}/{row.id}"
    resp = client().patch(url, {"status": "suspended"}, format="json")
    assert resp.status_code == 200
    assert resp.json()["status"] == "suspended"
    assert Tenant.objects.get(id=row.id).status == 0  # 两态正典写侧 active->1 其余->0
    resp = client().patch(url, {"status": "active"}, format="json")
    assert resp.json()["status"] == "active"
    assert Tenant.objects.get(id=row.id).status == 1


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I04")
def test_patch_unknown_id_404() -> None:
    resp = client().patch(f"{LIST_URL}/{uuid.uuid4()}", {"name": "x-y"}, format="json")
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I04")
def test_patch_empty_body_unchanged() -> None:
    """{} 显式空对象：oracle zod 全 optional 通过 → 原样返回（updatedAt 不动）。"""
    from tenants.models import Tenant

    assert client().post(LIST_URL, {"tenantKey": "dj-patch-e", "name": "空补丁"}, format="json")
    row = Tenant.objects.get(tenant_key="dj-patch-e")
    before = client().get(f"{LIST_URL}/{row.id}").json()
    resp = client().patch(f"{LIST_URL}/{row.id}", {}, format="json")
    assert resp.status_code == 200
    assert resp.json() == before


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I04")
def test_patch_no_body_400() -> None:
    """无 body：oracle req.json() catch null → zod fail → 400（非空补丁语义）。"""
    from tenants.models import Tenant

    assert client().post(LIST_URL, {"tenantKey": "dj-patch-n", "name": "无体补丁"}, format="json")
    row = Tenant.objects.get(tenant_key="dj-patch-n")
    resp = client().patch(f"{LIST_URL}/{row.id}")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I04")
def test_patch_non_dict_body_400() -> None:
    from tenants.models import Tenant

    assert client().post(LIST_URL, {"tenantKey": "dj-patch-nd", "name": "非字典"}, format="json")
    row = Tenant.objects.get(tenant_key="dj-patch-nd")
    resp = client().patch(f"{LIST_URL}/{row.id}", ["not", "a", "dict"], format="json")
    assert resp.status_code == 400
    assert resp.json()["code"] == "BAD_REQUEST"


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I04")
def test_patch_unknown_keys_stripped_200() -> None:
    """oracle zod strip：未知键剥离后为空补丁 → 原样返回。"""
    from tenants.models import Tenant

    assert client().post(LIST_URL, {"tenantKey": "dj-patch-u", "name": "未知键"}, format="json")
    row = Tenant.objects.get(tenant_key="dj-patch-u")
    before = client().get(f"{LIST_URL}/{row.id}").json()
    resp = client().patch(f"{LIST_URL}/{row.id}", {"foo": "bar"}, format="json")
    assert resp.status_code == 200
    assert resp.json() == before


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I04")
def test_patch_validation_400s() -> None:
    """oracle zod 边界：name min2/max128、tenantKey min2/max64、status 两态枚举。"""
    from tenants.models import Tenant

    assert client().post(LIST_URL, {"tenantKey": "dj-patch-v", "name": "校验面"}, format="json")
    row = Tenant.objects.get(tenant_key="dj-patch-v")
    url = f"{LIST_URL}/{row.id}"
    for bad in ({"name": "a"}, {"name": "x" * 129}, {"tenantKey": "a"}, {"tenantKey": "x" * 65}):
        resp = client().patch(url, bad, format="json")
        assert resp.status_code == 400, bad
        assert resp.json()["code"] == "BAD_REQUEST"
    resp = client().patch(url, {"status": "disabled"}, format="json")
    assert resp.status_code == 400  # 两态正典 active|suspended，admin_clients 别名族不混用


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I04")
def test_patch_tenant_key_conflict_409() -> None:
    """oracle 23505 → 409 CONFLICT（与 create 同族信封）。"""
    assert client().post(LIST_URL, {"tenantKey": "dj-patch-c1", "name": "占键租户"}, format="json")
    assert client().post(LIST_URL, {"tenantKey": "dj-patch-c2", "name": "改键租户"}, format="json")
    from tenants.models import Tenant

    row = Tenant.objects.get(tenant_key="dj-patch-c2")
    resp = client().patch(f"{LIST_URL}/{row.id}", {"tenantKey": "dj-patch-c1"}, format="json")
    assert resp.status_code == 409
    assert resp.json()["code"] == "CONFLICT"


# ---------- I05 删除租户（oracle DELETE：预查 404 / 204，DB FK 级联） ----------


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I05")
def test_delete_unauthenticated_401() -> None:
    resp = APIClient().delete(f"{LIST_URL}/{uuid.uuid4()}")
    assert resp.status_code == 401


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I05")
def test_delete_204_repeat_404_detail_404() -> None:
    """CT I33 正典：首删 204 + 幂等重复删 404（oracle 预查形）。"""
    from tenants.models import Tenant

    assert client().post(LIST_URL, {"tenantKey": "dj-del-a", "name": "待删租户"}, format="json")
    row = Tenant.objects.get(tenant_key="dj-del-a")
    resp = client().delete(f"{LIST_URL}/{row.id}")
    assert resp.status_code == 204
    assert not resp.content  # 204 空 body
    assert client().delete(f"{LIST_URL}/{row.id}").status_code == 404
    assert client().get(f"{LIST_URL}/{row.id}").status_code == 404


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I05")
def test_delete_cascades_family_rows() -> None:
    """oracle 注记 FK ON DELETE CASCADE：成员/订阅行随租户删除消失。"""
    from tenants.models import Tenant, TenantApplication, TenantMember

    assert client().post(LIST_URL, {"tenantKey": "dj-del-c", "name": "级联租户"}, format="json")
    row = Tenant.objects.get(tenant_key="dj-del-c")
    assert TenantMember.objects.filter(tenant_id=row.id).exists()
    assert TenantApplication.objects.filter(tenant_id=row.id).exists()
    assert client().delete(f"{LIST_URL}/{row.id}").status_code == 204
    assert not TenantMember.objects.filter(tenant_id=row.id).exists()
    assert not TenantApplication.objects.filter(tenant_id=row.id).exists()


@pytest.mark.django_db
@pytest.mark.fn("M00.F01.I05")
def test_delete_unknown_id_404() -> None:
    resp = client().delete(f"{LIST_URL}/{uuid.uuid4()}")
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"
