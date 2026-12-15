"""me 域路由 —— 4 op（挂 /api/v1/ 前缀）。switch 的 path 参数与 admin detail
的 <uuid:tenant_id> → {id} 替换规则撞名，换名 me_tenant_id 让 route-parity 的
_normalize 精确映射 {tenantId}（tests/test_route_parity.py）。"""

from __future__ import annotations

from django.urls import path

from me.views import MyMenusView, MyTenantsView, SwitchTenantView, WhoamiView

app_name = "me"

urlpatterns = [
    path("me", WhoamiView.as_view()),
    path("me/tenants", MyTenantsView.as_view()),
    path("me/tenants/<uuid:me_tenant_id>/switch", SwitchTenantView.as_view()),
    path("me/menus", MyMenusView.as_view()),
]
