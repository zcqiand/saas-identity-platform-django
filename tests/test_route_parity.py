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
    "POST /api/v1/auth/login": "M01.F04.I01",
    "POST /api/v1/auth/logout": "M01.F04.I06",
    "POST /api/v1/oauth/authorize": "M04.F03.I01",
    "POST /api/v1/oauth/token": "M04.F03.I02",
    "GET /api/v1/me": "M01.F01.I01",
    "GET /api/v1/me/tenants": "M01.F03.I01",
    "POST /api/v1/me/tenants/{tenantId}/switch": "M01.F03.I02",
    "GET /api/v1/me/menus": "M04.F04.I08",
}


def _walk(patterns: list, prefix: str = ""):
    for p in patterns:
        if isinstance(p, URLPattern):
            yield prefix + str(p.pattern)
        elif isinstance(p, URLResolver):
            yield from _walk(p.url_patterns, prefix + str(p.pattern))


def _normalize(route: str) -> str:
    normalized = ("/" + route).replace("<uuid:tenant_id>", "{id}")
    # me switch 的 path 参数换名 me_tenant_id 避让 admin 的 tenant_id→{id} 规则
    # （两处替换都是 URL 段级，互不重叠）
    normalized = normalized.replace("<uuid:me_tenant_id>", "{tenantId}")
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
