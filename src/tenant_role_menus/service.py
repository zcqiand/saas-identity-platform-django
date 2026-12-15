"""tenant_role_menus 域 service —— 3 op（M00.F04.I02-I04，切片批 T5）。

rails replace_grants 正典 + nextjs oracle 前置校验镜像：
- GET: ensureRole (tenant_id, role_id) -> 404; menuIds ordered asc (rails);
  updatedAt = role.updated_at (rails canonical, deterministic).
- PUT: menuIds must be list of UUID strings -> 400; unknown menuId -> 400
  MENU_NOT_FOUND (2026-12-08 ruling 2: UUID-valid but no sys_menu row would hit
  FK 500, so validate before write); full replace as transactional delta
  (delete not-in-set + insert missing) + role.updated_at touch (rails).
- DELETE: delete junction rows by role_id -> 204 (nextjs oracle: no role
  pre-check; idempotent clear).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from django.db import transaction
from django.utils import timezone

from authn.errors import ApiError, BadRequestError, NotFoundError

if TYPE_CHECKING:
    from entities.models import SysRole


class MenuNotFoundError(ApiError):
    """Unknown menuId -> 400 MENU_NOT_FOUND (2026-12-08 ruling)."""

    status_code = 400
    code = "MENU_NOT_FOUND"


def _iso_ms(value: datetime) -> str:
    utc = value.astimezone(UTC)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def _ensure_role(tenant_id: uuid.UUID, role_id: uuid.UUID) -> SysRole:
    from entities import models as entities

    role = entities.SysRole.objects.filter(tenant_id=tenant_id, id=role_id).first()
    if role is None:
        raise NotFoundError("Role not found")
    return role


def _parse_menu_ids(body: dict[str, object] | None) -> list[uuid.UUID]:
    """zod {menuIds: uuid[]} mirror; non-list / non-UUID items -> 400."""
    raw = body.get("menuIds") if isinstance(body, dict) else None
    if not isinstance(raw, list):
        raise BadRequestError("Invalid body: menuIds must be a list")
    parsed: list[uuid.UUID] = []
    for item in raw:
        if not isinstance(item, str):
            raise BadRequestError("Invalid body: menuIds must be UUID strings")
        try:
            parsed.append(uuid.UUID(item))
        except ValueError as exc:
            raise BadRequestError("Invalid body: menuIds must be UUID strings") from exc
    return parsed


class TenantRoleMenusService:
    """tenant_role_menus orchestration (module singleton consumed by views)."""

    def get_grant(self, tenant_id: uuid.UUID, role_id: uuid.UUID) -> dict[str, object]:
        from entities import models as entities

        role = _ensure_role(tenant_id, role_id)
        menu_ids = [
            str(row)
            for row in entities.SysRoleMenu.objects.filter(role_id=role.id)
            .order_by("menu_id")
            .values_list("menu_id", flat=True)
        ]
        return {
            "roleId": str(role.id),
            "tenantId": str(role.tenant_id),
            "menuIds": menu_ids,
            "updatedAt": _iso_ms(role.updated_at),
        }

    def put_grant(
        self, tenant_id: uuid.UUID, role_id: uuid.UUID, body: dict[str, object] | None
    ) -> dict[str, object]:
        from entities import models as entities

        menu_ids = _parse_menu_ids(body)
        role = _ensure_role(tenant_id, role_id)
        existing = set(
            entities.SysMenu.objects.filter(id__in=menu_ids).values_list("id", flat=True)
        )
        missing = [str(m) for m in menu_ids if m not in existing]
        if missing:
            raise MenuNotFoundError(f"Unknown menuIds: {', '.join(missing)}")
        with transaction.atomic():
            if menu_ids:
                entities.SysRoleMenu.objects.filter(role_id=role.id).exclude(
                    menu_id__in=menu_ids
                ).delete()
                for menu_id in menu_ids:
                    entities.SysRoleMenu.objects.get_or_create(role_id=role.id, menu_id=menu_id)
            else:
                entities.SysRoleMenu.objects.filter(role_id=role.id).delete()
            role.updated_at = timezone.now()
            role.save(update_fields=["updated_at"])
        return {
            "roleId": str(role.id),
            "tenantId": str(role.tenant_id),
            "menuIds": [str(m) for m in menu_ids],
            "updatedAt": _iso_ms(role.updated_at),
        }

    def delete_grant(self, role_id: uuid.UUID) -> None:
        from entities import models as entities

        # M-1 fix round 1: idempotent canonical (nextjs/rails unconditional 204) --
        # no role pre-check; dead role ids clear nothing and still 204.
        entities.SysRoleMenu.objects.filter(role_id=role_id).delete()
        return None
