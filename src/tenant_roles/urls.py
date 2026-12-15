"""tenant_roles 域路由 —— config/urls.py api/v1/ 前缀下挂载。"""

from __future__ import annotations

from django.urls import URLPattern, path

from tenant_roles.views import TenantRoleDetailView, TenantRolesView

app_name = "tenant_roles"

urlpatterns: list[URLPattern] = [
    path("tenants/<uuid:tenant_id>/roles", TenantRolesView.as_view()),
    path("tenants/<uuid:tenant_id>/roles/<uuid:role_id>", TenantRoleDetailView.as_view()),
]
