"""tenant_roles 域 service —— 5 op（M00.F03.I01-I05，切片批 T5）。

契约 SSOT：shared emit openapi + CT tenant-roles-read/write 黑盒仲裁；
实现按 nextjs oracle（REQ-2026-046）+ rails 正典镜像：
- list：分页 0 基缺省 0 / pageSize 缺省 20 上限 100（review focus：saas 0 基切片）；
  排序 created_at asc, id asc（2026-09-12 四方 live 对齐）；wrapper {items,page,
  pageSize,total}；Role 9 键（9/7 SSOT pivot 后形状，description null → 键省略）
- create：clientId/roleCode/roleName 必填（zod min1/max64 镜像）→ 400 BAD_REQUEST；
  成功 200（nextjs NextResponse.json 缺省）
- detail/patch/delete：scope (tenant_id, id)，miss → 404 NOT_FOUND（rails
  locate_role 语义）；patch 只 roleName/description/status（zod 剥离其余键）；
  delete rails 正典：junction 无 DB 级 cascade，事务内先清 sys_role_menu /
  tenant_member_role 再删角色 → 204，重复删 404
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from django.db import transaction
from django.utils import timezone

from authn.errors import BadRequestError, NotFoundError

if TYPE_CHECKING:
    from entities.models import SysRole

_ROLE_REQUIRED = ("clientId", "roleCode", "roleName")


def _iso_ms(value: datetime) -> str:
    """toISOString 形状（ms 精度 + Z）；TIME_ZONE aware → UTC。"""
    utc = value.astimezone(UTC)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def _str_field(body: dict[str, object], key: str) -> object:
    value = body.get(key)
    if not isinstance(value, str) or not (1 <= len(value) <= 64):
        raise BadRequestError(f"Invalid body: {key} required (1..64)")
    return value


def _role_row(role: SysRole) -> dict[str, object]:
    payload: dict[str, object] = {
        "id": str(role.id),
        "tenantId": str(role.tenant_id),
        "clientId": role.client_id,
        "roleCode": role.role_code,
        "roleName": role.role_name,
        "isPreset": role.is_preset,
        "status": role.status,
        "createdAt": _iso_ms(role.created_at),
        "updatedAt": _iso_ms(role.updated_at),
    }
    if role.description is not None:
        payload["description"] = role.description
    return payload


def _locate(tenant_id: uuid.UUID, role_id: uuid.UUID) -> SysRole:
    from entities import models as entities

    role = entities.SysRole.objects.filter(tenant_id=tenant_id, id=role_id).first()
    if role is None:
        raise NotFoundError("Role not found")
    return role


class TenantRolesService:
    """tenant_roles 域编排（view 层消费模块单例）。"""

    def list_roles(self, tenant_id: uuid.UUID, page: int, page_size: int) -> dict[str, object]:
        from entities import models as entities

        queryset = entities.SysRole.objects.filter(tenant_id=tenant_id).order_by("created_at", "id")
        total = queryset.count()
        rows = list(queryset[page * page_size : (page + 1) * page_size])
        return {
            "items": [_role_row(row) for row in rows],
            "page": page,
            "pageSize": page_size,
            "total": total,
        }

    def create_role(
        self, tenant_id: uuid.UUID, body: dict[str, object] | None
    ) -> dict[str, object]:
        from entities import models as entities

        if not isinstance(body, dict):
            raise BadRequestError("Invalid body: JSON object required")
        for key in _ROLE_REQUIRED:
            _str_field(body, key)
        raw_description = body.get("description")
        role = entities.SysRole.objects.create(
            tenant_id=tenant_id,
            client_id=str(body["clientId"]),
            role_code=str(body["roleCode"]),
            role_name=str(body["roleName"]),
            description=raw_description if isinstance(raw_description, str) else None,
        )
        role.refresh_from_db()  # db_default（id/created_at/updated_at）PG 侧回读
        return _role_row(role)

    def get_role(self, tenant_id: uuid.UUID, role_id: uuid.UUID) -> dict[str, object]:
        return _role_row(_locate(tenant_id, role_id))

    def patch_role(
        self, tenant_id: uuid.UUID, role_id: uuid.UUID, body: dict[str, object] | None
    ) -> dict[str, object]:
        if not isinstance(body, dict):
            raise BadRequestError("Invalid body: JSON object required")
        role = _locate(tenant_id, role_id)
        patch: dict[str, object] = {}
        if "roleName" in body:
            patch["role_name"] = _str_field(body, "roleName")
        if "description" in body and isinstance(body["description"], str):
            patch["description"] = body["description"]
        if "status" in body:
            if not isinstance(body["status"], int):
                raise BadRequestError("Invalid body: status must be int")
            patch["status"] = body["status"]
        patch["updated_at"] = timezone.now()
        for field, value in patch.items():
            setattr(role, field, value)
        role.save(update_fields=list(patch.keys()))
        return _role_row(role)

    def delete_role(self, tenant_id: uuid.UUID, role_id: uuid.UUID) -> None:
        from entities import models as entities

        role = _locate(tenant_id, role_id)
        with transaction.atomic():
            # rails 正典：junction 无 DB 级 cascade，删角色先清两张 junction
            entities.SysRoleMenu.objects.filter(role_id=role.id).delete()
            entities.TenantMemberRole.objects.filter(role_id=role.id).delete()
            role.delete()
