"""authn 域路由 —— auth 2 op（挂 /api/v1/ 前缀）。"""

from __future__ import annotations

from django.urls import path

from authn.views import LoginView, LogoutView

app_name = "authn"

urlpatterns = [
    path("auth/login", LoginView.as_view()),
    path("auth/logout", LogoutView.as_view()),
]
