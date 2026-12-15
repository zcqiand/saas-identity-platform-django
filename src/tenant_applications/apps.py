from __future__ import annotations

from django.apps import AppConfig


class TenantApplicationsConfig(AppConfig):
    name = "tenant_applications"
    verbose_name = "tenant_applications domain (tenant application subscriptions)"
