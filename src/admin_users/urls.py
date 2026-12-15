"""admin_users 域路由 —— 1 op（挂 /api/v1/ 前缀）。"""

from __future__ import annotations

from django.urls import URLPattern, path

from admin_users.views import AdminUsersView

app_name = "admin_users"

urlpatterns: list[URLPattern] = [
    path("admin/users", AdminUsersView.as_view()),
]
