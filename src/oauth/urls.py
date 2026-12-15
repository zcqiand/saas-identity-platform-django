"""oauth domain routes -- the two oauth ops (mounted under /api/v1/)."""

from __future__ import annotations

from django.urls import path

from oauth.views import AuthorizeView, TokenView

app_name = "oauth"

urlpatterns = [
    path("oauth/authorize", AuthorizeView.as_view()),
    path("oauth/token", TokenView.as_view()),
]
