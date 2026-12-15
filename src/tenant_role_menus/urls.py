"""tenant_role_menus 域路由 —— config/urls.py api/v1/ 前缀下挂载。"""

from __future__ import annotations

from django.urls import URLPattern, path

from tenant_role_menus.views import TenantRoleMenusView

app_name = "tenant_role_menus"

urlpatterns: list[URLPattern] = [
    path("tenants/<uuid:tenant_id>/roles/<uuid:role_id>/menus", TenantRoleMenusView.as_view()),
]
