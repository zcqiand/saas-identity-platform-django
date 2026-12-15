"""oauth 域请求 serializer —— 契约 AuthorizeCodeRequest / TokenRequest 形状（DRF 非
生成物，authn 域同款）。字段名 camelCase 是契约键（`# noqa: N815` 豁免，T2 先例）。

- authorize 五键：clientId / redirectUri / responseType / scope / state——scope 必填
  非空（2026-12-08 人裁③：shared AuthorizeCodeRequest.scope @minLength(1)；缺/空
  400 验证层拒绝，家族正典非 fastapi 422）
- token 三必填 + 三可选：grantType / clientId 必填；code / refreshToken / redirectUri
  按 grant 路由后由 service 校验（缺 → 400 INVALID_REQUEST）
"""

from __future__ import annotations

from rest_framework import serializers


class AuthorizeCodeRequestSerializer(serializers.Serializer[dict[str, str]]):
    """shared AuthorizeCodeRequest 五键（scope 必填非空，人裁③）。"""

    clientId = serializers.CharField(allow_blank=False, allow_null=False)  # noqa: N815
    redirectUri = serializers.CharField(allow_blank=False, allow_null=False)  # noqa: N815
    responseType = serializers.CharField(allow_blank=False, allow_null=False)  # noqa: N815
    scope = serializers.CharField(allow_blank=False, allow_null=False)  # noqa: N815
    state = serializers.CharField(allow_blank=False, allow_null=False)  # noqa: N815


class TokenRequestSerializer(serializers.Serializer[dict[str, str | None]]):
    """shared TokenRequest：grantType/clientId 必填，其余按 grant 校验。"""

    grantType = serializers.CharField(allow_blank=False, allow_null=False)  # noqa: N815
    clientId = serializers.CharField(allow_blank=False, allow_null=False)  # noqa: N815
    code = serializers.CharField(required=False, allow_blank=True, allow_null=True)  # noqa: N815
    refreshToken = serializers.CharField(  # noqa: N815
        required=False, allow_blank=True, allow_null=True
    )
    redirectUri = serializers.CharField(  # noqa: N815
        required=False, allow_blank=True, allow_null=True
    )
