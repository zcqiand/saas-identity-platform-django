"""tenant_members 域 service —— 7 op（切片批 T5）。

契约 SSOT：shared emit openapi + CT tenant-members 四文件黑盒仲裁；nextjs oracle
全镜像 + rails 正典。要点：分页 0 基；status 过滤四值枚举 unknown -> 400；relink
复用（2026-11-05 人裁）；password plain: 前缀；junction 双 bare PK 只单列 filter。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from django.db import transaction
from django.utils import timezone

from authn.errors import ApiError, BadRequestError, NotFoundError


class _ConflictError(ApiError):
    """409 family envelope (nextjs oracle ALREADY_MEMBER / USER_CONFLICT)."""

    status_code = 409

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


if TYPE_CHECKING:
    from entities.models import SysUser, TenantMember

_MEMBER_STATUS = {1: "active", 2: "invited", 3: "suspended"}
_STATUS_WRITE = {"active": 1, "invited": 2, "suspended": 3, "disabled": 0}


def _member_status(value: int) -> str:
    return _MEMBER_STATUS.get(int(value), "disabled")


def _iso_ms(value: datetime) -> str:
    utc = value.astimezone(UTC)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def _user_row(user: SysUser, tenant_id: uuid.UUID, member: TenantMember) -> dict[str, object]:
    """flat 8-key User view (nextjs oracle toDto shape)."""
    return {
        "id": str(user.id),
        "tenantId": str(tenant_id),
        "username": user.username,
        "email": user.email,
        "status": _member_status(member.status),
        "roleIds": _role_ids_of(member.id),
        "createdAt": _iso_ms(user.created_at),
        "updatedAt": _iso_ms(user.updated_at),
    }


def _role_ids_of(member_id: uuid.UUID) -> list[str]:
    """roleIds truth chain: junction single-column filter only (dual bare PK)."""
    from entities import models as entities

    rows = (
        entities.TenantMemberRole.objects.filter(member_id=member_id)
        .order_by("role_id")
        .values_list("role_id", flat=True)
    )
    return [str(row) for row in rows]


def _locate(tenant_id: uuid.UUID, user_id: uuid.UUID) -> TenantMember:
    from entities import models as entities

    member = entities.TenantMember.objects.filter(tenant_id=tenant_id, user_id=user_id).first()
    if member is None:
        raise NotFoundError("User not found")
    return member


def _validate_member_body(body: dict[str, object] | None) -> tuple[str, str, str | None]:
    """zod CreateUserBody mirror: username 1..64, email basic shape, password 8..256."""
    if not isinstance(body, dict):
        raise BadRequestError("Invalid body")
    username = body.get("username")
    email = body.get("email")
    password = body.get("password")
    if not isinstance(username, str) or not (1 <= len(username) <= 64):
        raise BadRequestError("Invalid body: username required (1..64)")
    if not isinstance(email, str) or "@" not in email or not (1 <= len(email) <= 128):
        raise BadRequestError("Invalid body: email invalid")
    if password is not None and (not isinstance(password, str) or not (8 <= len(password) <= 256)):
        raise BadRequestError("password: size must be between 8 and 256")
    return username, email, password


class TenantMembersService:
    """tenant_members 域编排（view 层消费模块单例）。"""

    def list_users(
        self,
        tenant_id: uuid.UUID,
        page: int,
        page_size: int,
        status_filter: str | None,
    ) -> dict[str, object]:
        from entities import models as entities

        queryset = entities.TenantMember.objects.filter(tenant_id=tenant_id).order_by(
            "created_at", "id"
        )
        if status_filter is not None:
            status_num = _STATUS_WRITE.get(status_filter)
            if status_num is None:
                raise BadRequestError(f"Invalid status: {status_filter}")
            queryset = queryset.filter(status=status_num)
        total = queryset.count()
        rows = list(queryset[page * page_size : (page + 1) * page_size])
        user_ids = [row.user_id for row in rows]
        users = entities.SysUser.objects.in_bulk(user_ids)
        items = []
        for row in rows:
            user = users.get(row.user_id)
            if user is None:
                raise NotFoundError("User not found")
            items.append(_user_row(user, tenant_id, row))
        return {
            "items": items,
            "page": page,
            "pageSize": page_size,
            "total": total,
        }

    def create_user(
        self, tenant_id: uuid.UUID, body: dict[str, object] | None
    ) -> tuple[dict[str, object], int]:
        """relink semantics (2026-11-05 ruling): username OR email match existing
        sys_user -> reuse; in-tenant duplicate -> 409 ALREADY_MEMBER; split match
        -> 409 USER_CONFLICT; new user path: password required, plain: prefix."""
        from entities import models as entities

        username, email, password = _validate_member_body(body)
        from django.db.models import Q

        matched = list(
            entities.SysUser.objects.filter(Q(username=username) | Q(email=email)).order_by("id")[
                :2
            ]
        )
        if len(matched) == 2:
            raise _ConflictError("USER_CONFLICT", "username and email match different users")
        if len(matched) == 1:
            existing = matched[0]
            already = entities.TenantMember.objects.filter(
                tenant_id=tenant_id, user_id=existing.id
            ).exists()
            if already:
                raise _ConflictError("ALREADY_MEMBER", "user is already a member of this tenant")
            member = entities.TenantMember.objects.create(
                tenant_id=tenant_id,
                user_id=existing.id,
                member_name=username,
                status=1,
            )
            member.refresh_from_db()
            return _user_row(existing, tenant_id, member), 201
        # new-user path: password required (relink reuse path may omit it,
        # 2026-11-05 contract change); stored with plain: prefix (family convention).
        create_password = password
        if create_password is None:
            raise BadRequestError("password is required when creating a new user")
        user = entities.SysUser.objects.create(
            username=username,
            email=email,
            password=f"plain:{create_password}",
        )
        user.refresh_from_db()
        member = entities.TenantMember.objects.create(
            tenant_id=tenant_id,
            user_id=user.id,
            member_name=username,
            status=1,
        )
        member.refresh_from_db()
        return _user_row(user, tenant_id, member), 201

    def get_user(self, tenant_id: uuid.UUID, user_id: uuid.UUID) -> dict[str, object]:
        from entities import models as entities

        member = _locate(tenant_id, user_id)
        user = entities.SysUser.objects.filter(id=member.user_id).first()
        if user is None:
            raise NotFoundError("User not found")
        return _user_row(user, tenant_id, member)

    def patch_user(
        self, tenant_id: uuid.UUID, user_id: uuid.UUID, body: dict[str, object] | None
    ) -> dict[str, object]:
        """PATCH applies email/mobile only (5.13-1: status key stripped, no write)."""
        from entities import models as entities

        member = _locate(tenant_id, user_id)
        patch: dict[str, object] = {}
        email = body.get("email") if isinstance(body, dict) else None
        mobile = body.get("mobile") if isinstance(body, dict) else None
        if email is not None:
            if not isinstance(email, str) or "@" not in email or not (1 <= len(email) <= 128):
                raise BadRequestError("Invalid body: email invalid")
            patch["email"] = email
        if mobile is not None:
            if not isinstance(mobile, str) or len(mobile) > 32:
                raise BadRequestError("Invalid body: mobile too long")
            patch["mobile"] = mobile
        if patch:
            patch["updated_at"] = timezone.now()
        user = entities.SysUser.objects.filter(id=member.user_id).first()
        if user is None:
            raise NotFoundError("User not found")
        if patch:
            for field, value in patch.items():
                setattr(user, field, value)
            user.save(update_fields=list(patch.keys()))
            user.refresh_from_db()
        return _user_row(user, tenant_id, member)

    def change_status(
        self, tenant_id: uuid.UUID, user_id: uuid.UUID, body: dict[str, object] | None
    ) -> dict[str, object]:
        """status endpoint (M00.F02.I08): rails 双写 tenant_member.status and
        sys_user.status (family ruling); unknown status -> 400; miss -> 404."""
        from entities import models as entities

        status_str = body.get("status") if isinstance(body, dict) else None
        if not isinstance(status_str, str) or status_str not in _STATUS_WRITE:
            raise BadRequestError(f"Invalid status: {status_str}")
        member = _locate(tenant_id, user_id)
        status_num = _STATUS_WRITE[status_str]
        with transaction.atomic():
            member.status = status_num
            member.updated_at = timezone.now()
            member.save(update_fields=["status", "updated_at"])
            user = entities.SysUser.objects.filter(id=member.user_id).first()
            if user is None:
                raise NotFoundError("User not found")
            user.status = status_num
            user.updated_at = timezone.now()
            user.save(update_fields=["status", "updated_at"])
        return _user_row(user, tenant_id, member)

    def assign_roles(
        self, tenant_id: uuid.UUID, user_id: uuid.UUID, body: dict[str, object] | None
    ) -> dict[str, object]:
        """PUT member roles (M01.F02.I01): rails canonical — foreign role ids
        (other tenants) silently ignored; junction delta replace in transaction."""
        from entities import models as entities

        raw = body.get("roleIds") if isinstance(body, dict) else None
        if not isinstance(raw, list) or any(not isinstance(r, str) for r in raw):
            raise BadRequestError("Invalid body: roleIds must be a list of strings")
        try:
            requested = [uuid.UUID(r) for r in raw]
        except ValueError as exc:
            raise BadRequestError("Invalid body: roleIds must be UUID strings") from exc
        member = _locate(tenant_id, user_id)
        valid_ids = list(
            entities.SysRole.objects.filter(tenant_id=tenant_id, id__in=requested)
            .order_by("id")
            .values_list("id", flat=True)
        )
        with transaction.atomic():
            if valid_ids:
                entities.TenantMemberRole.objects.filter(member_id=member.id).exclude(
                    role_id__in=valid_ids
                ).delete()
                for role_id in valid_ids:
                    entities.TenantMemberRole.objects.get_or_create(
                        member_id=member.id, role_id=role_id
                    )
            else:
                entities.TenantMemberRole.objects.filter(member_id=member.id).delete()
        user = entities.SysUser.objects.filter(id=member.user_id).first()
        if user is None:
            raise NotFoundError("User not found")
        return _user_row(user, tenant_id, member)

    def delete_user(self, tenant_id: uuid.UUID, user_id: uuid.UUID) -> None:
        """DELETE member (M00.F02.I05): rails canonical — junction rows cleared,
        sys_user kept (relink reuse precondition); repeat delete -> 404."""
        from entities import models as entities

        member = _locate(tenant_id, user_id)
        with transaction.atomic():
            entities.TenantMemberRole.objects.filter(member_id=member.id).delete()
            member.delete()
