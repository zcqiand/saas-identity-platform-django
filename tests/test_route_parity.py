"""路由 parity（design-codegen.md）：django urls ⊇ manifest 切片 op（缺端点红），
wired ⊆ manifest 全量（私端点红）。manifest = scripts/gen-manifest.py 生成物（SSOT）。"""

from __future__ import annotations

import json
from pathlib import Path

from django.urls import URLPattern, URLResolver

from config.urls import urlpatterns

MANIFEST = json.loads(
    (Path(__file__).resolve().parent.parent / "generated" / "api_manifest.json").read_text(
        encoding="utf-8"
    )
)

# 本切片（REQ-2026-028）：契约路径 -> 功能子项
SLICE = {
    "GET /api/v1/admin/tenants": "M00.F01.I01",
    "POST /api/v1/admin/tenants": "M00.F01.I02",
    "GET /api/v1/admin/tenants/{id}": "M00.F01.I03",
    "PATCH /api/v1/admin/tenants/{id}": "M00.F01.I04",
    "DELETE /api/v1/admin/tenants/{id}": "M00.F01.I05",
    # admin 面（切片批 T6）：admin_clients 6 op + admin_users 1 op
    "GET /api/v1/admin/clients": "M04.F01.I01",
    "POST /api/v1/admin/clients": "M04.F01.I02",
    "GET /api/v1/admin/clients/{clientId}": "M04.F01.I03",
    "PATCH /api/v1/admin/clients/{clientId}": "M04.F01.I04",
    "DELETE /api/v1/admin/clients/{clientId}": "M04.F01.I05",
    "PATCH /api/v1/admin/clients/{clientId}/status": "M04.F02.I01",
    "GET /api/v1/admin/users": "M01.F05.I01",
    "POST /api/v1/auth/login": "M01.F04.I01",
    "POST /api/v1/auth/logout": "M01.F04.I06",
    "POST /api/v1/oauth/authorize": "M04.F03.I01",
    "POST /api/v1/oauth/token": "M04.F03.I02",
    "GET /api/v1/me": "M01.F01.I01",
    "GET /api/v1/me/tenants": "M01.F03.I01",
    "POST /api/v1/me/tenants/{tenantId}/switch": "M01.F03.I02",
    "GET /api/v1/me/menus": "M04.F04.I08",
    # tenants 子域其一（切片批 T5）：roles 5 / role-menus 3 / members 7
    "GET /api/v1/tenants/{tenantId}/roles": "M00.F03.I01",
    "POST /api/v1/tenants/{tenantId}/roles": "M00.F03.I02",
    "GET /api/v1/tenants/{tenantId}/roles/{roleId}": "M00.F03.I03",
    "PATCH /api/v1/tenants/{tenantId}/roles/{roleId}": "M00.F03.I04",
    "DELETE /api/v1/tenants/{tenantId}/roles/{roleId}": "M00.F03.I05",
    "GET /api/v1/tenants/{tenantId}/roles/{roleId}/menus": "M00.F04.I02",
    "PUT /api/v1/tenants/{tenantId}/roles/{roleId}/menus": "M00.F04.I03",
    "DELETE /api/v1/tenants/{tenantId}/roles/{roleId}/menus": "M00.F04.I04",
    "GET /api/v1/tenants/{tenantId}/members": "M00.F02.I01",
    "POST /api/v1/tenants/{tenantId}/members": "M00.F02.I02",
    "GET /api/v1/tenants/{tenantId}/members/{userId}": "M00.F02.I03",
    "PATCH /api/v1/tenants/{tenantId}/members/{userId}": "M00.F02.I04",
    "DELETE /api/v1/tenants/{tenantId}/members/{userId}": "M00.F02.I05",
    "PATCH /api/v1/tenants/{tenantId}/members/{userId}/status": "M00.F02.I08",
    "PUT /api/v1/tenants/{tenantId}/members/{userId}/roles": "M01.F02.I01",
    # tenants 子域其二 + clients/apps 面（切片批 T7）：applications 4 / menus 7 / public 1
    "GET /api/v1/tenants/{tenantId}/applications": "M00.F05.I01",
    "POST /api/v1/tenants/{tenantId}/applications": "M00.F05.I02",
    "PATCH /api/v1/tenants/{tenantId}/applications/{clientId}": "M00.F05.I03",
    "DELETE /api/v1/tenants/{tenantId}/applications/{clientId}": "M00.F05.I04",
    "GET /api/v1/clients/{clientId}/menus": "M04.F04.I01",
    "POST /api/v1/clients/{clientId}/menus": "M04.F04.I02",
    "GET /api/v1/clients/{clientId}/menus/{menuId}": "M04.F04.I03",
    "PATCH /api/v1/clients/{clientId}/menus/{menuId}": "M04.F04.I04",
    "DELETE /api/v1/clients/{clientId}/menus/{menuId}": "M04.F04.I05",
    "PUT /api/v1/clients/{clientId}/menus/{menuId}/reorder": "M04.F04.I06",
    "PATCH /api/v1/clients/{clientId}/menus/{menuId}/parent": "M04.F04.I07",
    "GET /api/v1/clients/{clientId}": "M04.F01.I06",
}


def _walk(patterns: list, prefix: str = ""):
    for p in patterns:
        if isinstance(p, URLPattern):
            yield prefix + str(p.pattern)
        elif isinstance(p, URLResolver):
            yield from _walk(p.url_patterns, prefix + str(p.pattern))


def _normalize(route: str) -> str:
    normalized = "/" + route
    if "/admin/tenants" in normalized:
        normalized = normalized.replace("<uuid:tenant_id>", "{id}")
    else:
        normalized = normalized.replace("<uuid:tenant_id>", "{tenantId}")
    normalized = normalized.replace("<uuid:me_tenant_id>", "{tenantId}")
    normalized = normalized.replace("<uuid:role_id>", "{roleId}")
    normalized = normalized.replace("<uuid:user_id>", "{userId}")
    # admin_clients 寻址=client_id 业务字符串列（非 UUID），str converter
    normalized = normalized.replace("<str:client_id>", "{clientId}")
    normalized = normalized.replace("<uuid:menu_id>", "{menuId}")
    return normalized.rstrip("/")


def _wired() -> set[str]:
    return {_normalize(r) for r in _walk(urlpatterns) if r}


def test_manifest_has_slice_ops() -> None:
    ops = {f"{o['method']} {o['path']}" for o in MANIFEST["operations"]}
    missing = SLICE.keys() - ops
    assert not missing, f"契约 manifest 缺切片 op: {missing}"


def test_slice_ops_all_wired() -> None:
    wired = _wired()
    for op, fid in SLICE.items():
        path = op.split(" ", 1)[1]
        assert path in wired, f"{fid} {op} 未按契约挂载"


# /health 是 healthcheck 探针非 OpenAPI 契约面 —— 唯一合法私路由（rails
# EXTRA_ROUTE_ALLOWLIST 同款：API 面只认生成物，infra 面不进 manifest）
EXTRA_ROUTE_ALLOWLIST = {"/health"}


def test_no_undocumented_routes() -> None:
    manifest_paths = {o["path"] for o in MANIFEST["operations"]}
    extra = _wired() - manifest_paths - EXTRA_ROUTE_ALLOWLIST
    assert not extra, f"未在契约 manifest 的私端点: {extra}"
