"""admin_clients 域路由 —— 6 op（挂 /api/v1/ 前缀）。

寻址=client_id 业务字符串列（非 UUID），str converter 全形状进视图 → 404
信封由服务层给出（UUID 形状的 DEAD_ID 同路）。
"""

from __future__ import annotations

from django.urls import URLPattern, path

from admin_clients.views import AdminClientDetailView, AdminClientStatusView, AdminClientsView

app_name = "admin_clients"

urlpatterns: list[URLPattern] = [
    path("admin/clients", AdminClientsView.as_view()),
    path("admin/clients/<str:client_id>", AdminClientDetailView.as_view()),
    path("admin/clients/<str:client_id>/status", AdminClientStatusView.as_view()),
]
