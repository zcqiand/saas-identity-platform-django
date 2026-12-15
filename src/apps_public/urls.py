"""apps_public domain routing (mounted under config/urls.py api/v1/ prefix)."""

from __future__ import annotations

from django.urls import URLPattern, path

from apps_public.views import ClientPublicView

app_name = "apps_public"

urlpatterns: list[URLPattern] = [
    path("clients/<str:client_id>", ClientPublicView.as_view()),
]
