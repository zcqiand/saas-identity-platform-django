"""tenant_applications domain routing (mounted under config/urls.py api/v1/ prefix)."""

from __future__ import annotations

from django.urls import URLPattern, path

from tenant_applications.views import (
    TenantApplicationDetailView,
    TenantApplicationsView,
)

app_name = "tenant_applications"

urlpatterns: list[URLPattern] = [
    path(
        "tenants/<uuid:tenant_id>/applications",
        TenantApplicationsView.as_view(),
    ),
    path(
        "tenants/<uuid:tenant_id>/applications/<str:client_id>",
        TenantApplicationDetailView.as_view(),
    ),
]
