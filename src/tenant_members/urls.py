"""tenant_members 域路由 —— config/urls.py api/v1/ 前缀下挂载。"""

from __future__ import annotations

from django.urls import URLPattern, path

from tenant_members.views import (
    TenantMemberDetailView,
    TenantMemberRolesView,
    TenantMemberStatusView,
    TenantMembersView,
)

app_name = "tenant_members"

urlpatterns: list[URLPattern] = [
    path("tenants/<uuid:tenant_id>/members", TenantMembersView.as_view()),
    path("tenants/<uuid:tenant_id>/members/<uuid:user_id>", TenantMemberDetailView.as_view()),
    path(
        "tenants/<uuid:tenant_id>/members/<uuid:user_id>/status",
        TenantMemberStatusView.as_view(),
    ),
    path("tenants/<uuid:tenant_id>/members/<uuid:user_id>/roles", TenantMemberRolesView.as_view()),
]
