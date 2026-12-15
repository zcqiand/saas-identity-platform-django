"""authn 域请求 serializer —— LoginRequest（契约三键：username/password/clientId）。"""

from __future__ import annotations

from rest_framework import serializers


class LoginRequestSerializer(serializers.Serializer[dict[str, str]]):
    """POST /auth/login 请求体；约束对齐契约 LoginRequest（1-64 / 1-128 / 必填）。"""

    username = serializers.CharField(min_length=1, max_length=64)
    password = serializers.CharField(min_length=1, max_length=128)
    clientId = serializers.CharField(min_length=1)  # noqa: N815 -- 契约字段名原样
