"""oauth 域 service —— rails app/services/oauth 全镜像（家族正典，切片批 T3）。

- AuthorizeService（authorize_service.rb 镜像）：Bearer 主体（tenant_id 取
  Principal claim，body tenantId 忽略）；responseType 必须 "code"；scope 必填非空
  （人裁③）；client 不存在 400；redirect 白名单精确相等或前缀+'?'（子路径不算）；
  code = "ac_<uuid>" 5 分钟，落 oauth_code（user/tenant 绑认证身份）。
- TokenService（token_service.rb 镜像）：双 grant。
  authorization_code：code 一次性消费（过期/redirect 不匹配整行废弃，重放 400）；
  claim 原子性——按 code 谓词整行删并校验影响行数（并发双请求只有一个赢家，
  禁 read-then-delete 裸删）；code 绑 clientId。
  refresh_token：revoked → 400；rotate 在同事务撤销旧行并签发新对（旧行还原语义，
  禁「旧废新未落」半态）；scope 继承 access token 行。
  错误恒 400 {code: INVALID_CLIENT/INVALID_GRANT/INVALID_REQUEST/
  UNSUPPORTED_GRANT_TYPE, message}（rails TokenError 镜像）。
- token 对落库镜像 rails persist_token_pair（T2 同款形状 + scope 锚定 access 行）；
  access JWT 本地 mint HS256（T2 AuthService._mint_access_token claims 同构）。
"""

from __future__ import annotations

import hmac
import time
import uuid
from datetime import timedelta
from typing import TYPE_CHECKING, cast

import jwt as pyjwt
from django.conf import settings as dj_settings
from django.db import transaction
from django.utils import timezone

from authn.errors import ApiError, BadRequestError, InvalidCredentialsError

if TYPE_CHECKING:
    from auth import Principal

    from entities.models import OauthCode


class TokenError(ApiError):
    """token 端点错误码走 body {code: INVALID_*}（rails TokenError 镜像，恒 400）。"""

    status_code = 400

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def redirect_allowed(allowed_csv: str | None, redirect_uri: str | None) -> bool:
    """redirect 白名单：精确相等 或 前缀+'?' 边界（子路径不算）——rails mirror。
    DB 列是逗号拼接串（shared seed-db.mjs redirectUris join(",")）。"""
    if not redirect_uri:
        return False
    for allowed in (allowed_csv or "").split(","):
        allowed = allowed.strip()
        if not allowed:
            continue
        if redirect_uri == allowed:
            return True
        if (
            redirect_uri.startswith(allowed)
            and redirect_uri[len(allowed) : len(allowed) + 1] == "?"
        ):
            return True
    return False


class AuthorizeService:
    """授权码签发（rails Oauth::AuthorizeService 镜像）。"""

    def call(self, params: dict[str, object], principal: Principal) -> dict[str, object]:
        """params = serializer validated（camelCase 键）；principal = request.user
        （BearerAuthentication 产出的 Principal；测试 double 同属性面）。"""
        from entities import models as entities

        client_id = cast(str, params["clientId"])
        redirect_uri = cast(str, params["redirectUri"])
        if params["responseType"] != "code":
            raise BadRequestError('responseType: must be "code"')
        # scope 契约必填（2026-12-08 人裁③）：授权码必须锚定 scope 落库供 token
        # 交换校验，缺/空 400 拒绝，不落行。
        scope = cast(str, params.get("scope") or "")
        if not scope:
            raise BadRequestError("INVALID_REQUEST: scope required")
        client = entities.OauthClient.objects.filter(client_id=client_id).first()
        if client is None:
            raise BadRequestError(f"INVALID_CLIENT: unknown clientId {client_id}")
        if not redirect_allowed(client.redirect_uris, redirect_uri):
            raise BadRequestError(f"INVALID_REDIRECT_URI: {redirect_uri}")
        tenant_id = principal.tenant_id
        if tenant_id is None:
            # rails decode_bearer! 镜像：无 tenant_id claim → 401
            raise InvalidCredentialsError("missing tenant_id claim")
        code = f"ac_{uuid.uuid4()}"
        entities.OauthCode.objects.create(
            code=code,
            client_id=client_id,
            user_id=principal.id,
            tenant_id=tenant_id,
            redirect_uri=redirect_uri,
            scope=scope,
            expires_at=timezone.now() + timedelta(minutes=5),
        )
        return {"code": code, "state": params["state"]}


class TokenService:
    """token 双 grant（rails Oauth::TokenService 镜像）。"""

    def call(self, params: dict[str, object]) -> dict[str, object]:
        from entities import models as entities

        if entities.OauthClient.objects.filter(client_id=params["clientId"]).first() is None:
            raise TokenError("INVALID_CLIENT", f"unknown clientId {params['clientId']}")
        grant_type = params["grantType"]
        if grant_type == "authorization_code":
            return self._exchange_code(params)
        if grant_type == "refresh_token":
            return self._rotate_refresh(params)
        raise TokenError("UNSUPPORTED_GRANT_TYPE", f"unsupported grantType {grant_type}")

    # ----- authorization_code grant -----

    def _exchange_code(self, params: dict[str, object]) -> dict[str, object]:
        from entities import models as entities

        code = cast(str, params.get("code") or "")
        redirect_uri = cast(str, params.get("redirectUri") or "")
        if not code:
            raise TokenError("INVALID_REQUEST", "code is required")
        if not redirect_uri:
            raise TokenError("INVALID_REQUEST", "redirectUri is required")
        row = entities.OauthCode.objects.filter(code=code).first()
        if row is None or row.client_id != params["clientId"]:
            raise TokenError("INVALID_GRANT", "code 不存在或已被使用")
        error = self._rejection_of(row, redirect_uri)
        if error is not None:
            raise error
        # claim 原子性（5.123①）：删除按 code 谓词整行删并校验影响行数——并发双
        # 请求只有一个赢家，「读到行但删除未生效」的输家必须拒签（rails mirror）。
        claimed, _ = entities.OauthCode.objects.filter(code=row.code).delete()
        if claimed == 0:
            raise TokenError("INVALID_GRANT", "code 不存在或已被使用")
        return self._issue(row.client_id, row.user_id, row.tenant_id, row.scope)

    # 过期 / redirect 不匹配的整行废弃（重放 400）；None = 通过，可进入原子 claim
    def _rejection_of(self, row: OauthCode, redirect_uri: str) -> TokenError | None:
        from entities import models as entities

        if row.expires_at <= timezone.now():
            entities.OauthCode.objects.filter(code=row.code).delete()
            return TokenError("INVALID_GRANT", "expired code")
        if not hmac.compare_digest(str(row.redirect_uri or ""), str(redirect_uri)):
            return TokenError("INVALID_GRANT", "redirectUri mismatch")
        return None

    # ----- refresh_token grant -----

    def _rotate_refresh(self, params: dict[str, object]) -> dict[str, object]:
        from entities import models as entities

        refresh_token = params.get("refreshToken") or ""
        if not refresh_token:
            raise TokenError("INVALID_REQUEST", "refreshToken is required")
        row = entities.OauthRefreshToken.objects.filter(refresh_token=refresh_token).first()
        if row is None:
            raise TokenError("INVALID_GRANT", "refresh token 不存在")
        if row.revoked:
            raise TokenError("INVALID_GRANT", "revoked refresh_token")
        scope = None
        access = entities.OauthAccessToken.objects.filter(id=row.access_token_id).first()
        if access is not None:
            scope = access.scope
        # 轮换段原子性（5.123②）：撤销旧行与签发新对同事务——签发段失败回滚，
        # 旧行 revoked 还原，refresh 可重试（rails mirror）。
        with transaction.atomic():
            row.revoked = True
            row.save(update_fields=["revoked"])
            return self._issue(row.client_id, row.user_id, row.tenant_id, scope)

    # ----- 签发段（rails issue/persist_token_pair 镜像）-----

    def _issue(
        self,
        client_id: str,
        user_id: uuid.UUID | None,
        tenant_id: uuid.UUID | None,
        scope: str | None,
    ) -> dict[str, object]:
        refresh_token = self._persist_token_pair(client_id, user_id, tenant_id, scope)
        return {
            "accessToken": self._mint_access_token(user_id, tenant_id),
            "refreshToken": refresh_token,
            "tokenType": "Bearer",
            "expiresIn": dj_settings.JWT_TTL_SECONDS,
            # rails scope.to_s.split(',').join(' ') 镜像（DB 逗号串 → 响应空格串）
            "scope": " ".join((scope or "").split(",")),
            "userId": str(user_id),
            "clientId": client_id,
            "tenantId": str(tenant_id),
        }

    def _persist_token_pair(
        self,
        client_id: str,
        user_id: uuid.UUID | None,
        tenant_id: uuid.UUID | None,
        scope: str | None,
    ) -> str:
        """rails persist_token_pair 镜像（T2 AuthService 同款形状 + scope 锚定）：
        access 行 token_id=at_<uuid>/access_token="n/a"/1h + refresh 行 rt_<uuid>/30d，
        两行都带 tenant_id 供 refresh rotate 继承。"""
        from entities import models as entities

        now = timezone.now()
        token = entities.OauthAccessToken.objects.create(
            token_id=f"at_{uuid.uuid4()}",
            access_token="n/a",
            client_id=client_id,
            user_id=user_id,
            tenant_id=tenant_id,
            scope=scope,
            expires_at=now + timedelta(hours=1),
            revoked=False,
        )
        refresh_token = f"rt_{uuid.uuid4()}"
        entities.OauthRefreshToken.objects.create(
            refresh_token=refresh_token,
            access_token_id=token.id,
            client_id=client_id,
            user_id=user_id,
            tenant_id=tenant_id,
            expires_at=now + timedelta(days=30),
        )
        return refresh_token

    def _mint_access_token(self, user_id: uuid.UUID | None, tenant_id: uuid.UUID | None) -> str:
        """HS256 本地 mint（T2 AuthService._mint_access_token claims 同构）：
        {sub, tenant_id, iat, exp=now+JWT_TTL_SECONDS, iss, aud}。"""
        now = int(time.time())
        claims: dict[str, object] = {
            "sub": str(user_id),
            "tenant_id": str(tenant_id),
            "iat": now,
            "exp": now + dj_settings.JWT_TTL_SECONDS,
            "iss": dj_settings.JWT_ISSUER,
            "aud": dj_settings.JWT_AUDIENCE,
        }
        return pyjwt.encode(claims, dj_settings.JWT_SIGNING_KEY, algorithm="HS256")
