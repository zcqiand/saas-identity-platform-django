"""client_menus domain routing (mounted under config/urls.py api/v1/ prefix)."""

from __future__ import annotations

from django.urls import URLPattern, path

from client_menus.views import (
    ClientMenuDetailView,
    ClientMenuParentView,
    ClientMenuReorderView,
    ClientMenusView,
)

app_name = "client_menus"

urlpatterns: list[URLPattern] = [
    path("clients/<str:client_id>/menus", ClientMenusView.as_view()),
    path(
        "clients/<str:client_id>/menus/<uuid:menu_id>",
        ClientMenuDetailView.as_view(),
    ),
    path(
        "clients/<str:client_id>/menus/<uuid:menu_id>/parent",
        ClientMenuParentView.as_view(),
    ),
    path(
        "clients/<str:client_id>/menus/<uuid:menu_id>/reorder",
        ClientMenuReorderView.as_view(),
    ),
]
