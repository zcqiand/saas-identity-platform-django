"""AuthService - login orchestration (local credential verify, family canonical).

Architecture ruling (controller round 1): saasp family canonical is LOCAL verify
(rails app/services/auth/login_service.rb full mirror; laravel LoginService /
SysUser::passwordMatches same source). Not the lab-family proxy form.

Family semantics mirrored (rails LoginService):
- unknown user and wrong password -> same 401 body (no existence leak)
- password check: "plain:{password}" prefix direct equal, else bcrypt fallback
- tenantId = first active(status=1) membership with tenant active, else 403
- availableTenants: active memberships, filtered to subscribed tenants when the
  clientId has a subscription set (rails available_tenants mirror)
- token pair persisted: access row access_token="n/a", refresh row rt_<uuid>
  30 days, both rows carry tenantId (refresh rotate inheritance semantics)
- unknown clientId -> 400 (rails ArgumentError mirror)
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import bcrypt
import jwt as pyjwt
from django.conf import settings as dj_settings
from django.utils import timezone

from authn.errors import AccessDeniedError, BadRequestError, InvalidCredentialsError

if TYPE_CHECKING:
    from entities.models import SysUser

# Family lockout constants (rails SysUser same source). Wiring deferred this slice
# (CT does not arbitrate; register_failure/reset mirror rails when wired).
LOCKOUT_THRESHOLD = 5
LOCKOUT_MINUTES = 15

_MEMBER_STATUS = {1: "active", 2: "invited", 3: "suspended"}
_USER_STATUS = {1: "active", 2: "invited"}


def _member_status(value: int) -> str:
    """tenant_member.status dict (rails/laravel Dicts::memberStatus mirror)."""
    return _MEMBER_STATUS.get(int(value), "disabled")


def _user_status(value: int) -> str:
    """sys_user.status dict (laravel/nextjs Dicts::userStatus mirror)."""
    return _USER_STATUS.get(int(value), "disabled")


def _iso_ms(value: datetime) -> str:
    """toISOString shape (ms precision + Z); Django returns TIME_ZONE aware -> UTC."""
    utc = value.astimezone(UTC)

    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def password_matches(stored: str, raw: str) -> bool:
    """Password check: plain prefix direct equal, else bcrypt fallback (InvalidHash -> False)."""
    if stored == f"plain:{raw}":
        return True
    if not stored.startswith(("$2a$", "$2b$", "$2y$")):
        return False
    return bcrypt.checkpw(raw.encode(), stored.encode())


class AuthService:
    """Login orchestration (local verify; view layer consumes a module singleton)."""

    def login(self, username: str, password: str, client_id: str) -> dict[str, object]:
        from entities import models as entities

        user = entities.SysUser.objects.filter(username=username).first()
        if user is None:
            raise InvalidCredentialsError("Invalid credentials")
        if not password_matches(user.password, password):
            raise InvalidCredentialsError("Invalid credentials")
        tenant_id = self._current_tenant_id(user)
        if not entities.OauthClient.objects.filter(client_id=client_id).exists():
            raise BadRequestError("unknown clientId")
        refresh_token = self._persist_token_pair(user, tenant_id, client_id)
        return self._payload(user, tenant_id, client_id, refresh_token)

    def _current_tenant_id(self, user: SysUser) -> uuid.UUID:
        """tenantId = first active membership with active tenant, else 403 (no None fallback)."""
        from entities import models as entities

        member = (
            entities.TenantMember.objects.filter(user_id=user.id, status=1)
            .order_by("created_at")
            .first()
        )
        if member is None:
            raise AccessDeniedError("no active tenant membership")
        tenant = entities.Tenant.objects.filter(id=member.tenant_id).first()
        if tenant is None or tenant.status != 1:
            raise AccessDeniedError("no active tenant")
        return member.tenant_id

    def _persist_token_pair(self, user: SysUser, tenant_id: uuid.UUID, client_id: str) -> str:
        """rails persist_token_pair mirror: access row "n/a" 1h + refresh rt_<uuid> 30d."""
        from entities import models as entities

        now = timezone.now()
        token = entities.OauthAccessToken.objects.create(
            token_id=f"at_{uuid.uuid4()}",
            access_token="n/a",
            client_id=client_id,
            user_id=user.id,
            tenant_id=tenant_id,
            expires_at=now + timedelta(hours=1),
            revoked=False,
        )
        refresh_token = f"rt_{uuid.uuid4()}"
        entities.OauthRefreshToken.objects.create(
            refresh_token=refresh_token,
            access_token_id=token.id,
            client_id=client_id,
            user_id=user.id,
            tenant_id=tenant_id,
            expires_at=now + timedelta(days=30),
        )
        return refresh_token

    def _payload(
        self, user: SysUser, tenant_id: uuid.UUID, client_id: str, refresh_token: str
    ) -> dict[str, object]:
        """Contract LoginResponse camelCase assembly (nextjs oracle shape)."""
        from entities import models as entities

        members = entities.TenantMember.objects.filter(user_id=user.id, status=1).order_by(
            "created_at"
        )
        subscribed = list(
            entities.TenantApplication.objects.filter(client_id=client_id).values_list(
                "tenant_id", flat=True
            )
        )
        if subscribed:
            members = members.filter(tenant_id__in=subscribed)
        rows = []
        for member in members:
            role_ids = list(
                entities.TenantMemberRole.objects.filter(member_id=member.id)
                .order_by("role_id")
                .values_list("role_id", flat=True)
            )
            rows.append(
                {
                    "id": str(member.id),
                    "userId": str(member.user_id),
                    "tenantId": str(member.tenant_id),
                    "roleIds": [str(r) for r in role_ids],
                    "status": _member_status(member.status),
                    "joinedAt": _iso_ms(member.created_at),
                }
            )
        return {
            "user": self._user_payload(user),
            "userId": str(user.id),
            "currentTenantId": str(tenant_id),
            "accessToken": self._mint_access_token(user.id, tenant_id),
            "refreshToken": refresh_token,
            "tokenType": "Bearer",
            "expiresIn": dj_settings.JWT_TTL_SECONDS,
            "clientId": client_id,
            "availableTenants": rows,
        }

    def _user_payload(self, user: SysUser) -> dict[str, object]:
        """Contract SysUser six keys (email omitted when null, nextjs oracle shape)."""
        data: dict[str, object] = {
            "id": str(user.id),
            "username": user.username,
            "status": _user_status(user.status),
            "createdAt": _iso_ms(user.created_at),
            "updatedAt": _iso_ms(user.updated_at),
        }
        if user.email:
            data["email"] = user.email
        return data

    def _mint_access_token(self, user_id: uuid.UUID, tenant_id: uuid.UUID) -> str:
        """HS256 local mint (claims family shape: sub/tenant_id + iss/aud/iat/exp)."""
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
