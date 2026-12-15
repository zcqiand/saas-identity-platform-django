"""tenant_applications 域 service —— 4 op（M00.F05.I01-I04，切片批 T7）。

契约 SSOT：shared emit openapi tenant-applications.tsp + CT
tests/tenant-applications.test.ts 黑盒仲裁；实现按 nextjs oracle
（REQ-2026-046）+ rails 正典镜像，CT 钉死档位优先：
- list：分页 0 基缺省 0 / pageSize 缺省 20 上限 100（infra.pagination 单源）；
  排序 created_at asc, id asc（T5 家族定序）；wrapper {items,page,pageSize,total}；
  行 5 键 + expireTime（null 缺省键省略，oracle toView `?? undefined` 镜像）
- subscribe：clientId 必填 min1 → 400；FK 目标先行校验（未知 clientId → 404，
  禁盲插撞 DB FK 500）；**dup 预检 → 400 clean message**（CT I75 钉死非 nextjs
  target 档位；nextjs oracle 是 409，rails 正典 400——CT wins）；expireTime 落库
  （ISO 解析，非 ISO → 400）；响应 201
- update：寻址 (tenant_id, client_id) 字符串列；status 数字透传 + 别名归一
  （0/pending→0、1/active/enabled→1、2/disabled→2，表外 → 400）；expireTime
  partial-update 语义（不带不改）；miss → 404 Subscription not found
- remove：miss → 404（nextjs oracle；rails 是 ifPresent 静默 204，CT 容差内取
  oracle）；成功 → 204
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from authn.errors import BadRequestError, NotFoundError

if TYPE_CHECKING:
    from entities.models import TenantApplication

_STATUS_ALIASES = {
    "0": 0,
    "pending": 0,
    "1": 1,
    "active": 1,
    "enabled": 1,
    "2": 2,
    "disabled": 2,
}


def _iso_ms(value: datetime) -> str:
    """toISOString 形状（ms 精度 + Z）；TIME_ZONE aware → UTC。"""
    utc = value.astimezone(UTC)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def _parse_expire_time(value: object) -> datetime | None:
    """ISO 字符串 → aware datetime；空/null → None；非 ISO → 400。"""
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise BadRequestError("Invalid body: expireTime must be ISO datetime") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _app_row(app: TenantApplication) -> dict[str, object]:
    payload: dict[str, object] = {
        "id": str(app.id),
        "tenantId": str(app.tenant_id),
        "clientId": app.client_id,
        "status": app.status,
        "createdAt": _iso_ms(app.created_at),
    }
    if app.expire_time is not None:
        payload["expireTime"] = _iso_ms(app.expire_time)
    return payload


def _locate(tenant_id: uuid.UUID, client_id: str) -> TenantApplication:
    """SSOT 寻址契约：path clientId = tenant_application.client_id 字符串列。"""
    from entities import models as entities

    row = entities.TenantApplication.objects.filter(
        tenant_id=tenant_id, client_id=client_id
    ).first()
    if row is None:
        raise NotFoundError("Subscription not found")
    return row


class TenantApplicationsService:
    """tenant_applications 域编排（view 层消费模块单例）。"""

    def list_applications(
        self, tenant_id: uuid.UUID, page: int, page_size: int
    ) -> dict[str, object]:
        from entities import models as entities

        queryset = entities.TenantApplication.objects.filter(tenant_id=tenant_id).order_by(
            "created_at", "id"
        )
        total = queryset.count()
        rows = list(queryset[page * page_size : (page + 1) * page_size])
        return {
            "items": [_app_row(row) for row in rows],
            "page": page,
            "pageSize": page_size,
            "total": total,
        }

    def subscribe(self, tenant_id: uuid.UUID, body: dict[str, object] | None) -> dict[str, object]:
        from entities import models as entities

        if not isinstance(body, dict):
            raise BadRequestError("Invalid body: JSON object required")
        client_id = body.get("clientId")
        if not isinstance(client_id, str) or len(client_id) < 1:
            raise BadRequestError("clientId is required")
        expire_time = _parse_expire_time(body.get("expireTime"))
        # FK 目标先行校验（oracle + rails 同款：未知 clientId → 404，非盲插）
        if not entities.OauthClient.objects.filter(client_id=client_id).exists():
            raise NotFoundError("Unknown clientId")
        # dup 预检 → 400 clean message（CT I75 钉死档位；禁 DB 诊断上 wire）
        if entities.TenantApplication.objects.filter(
            tenant_id=tenant_id, client_id=client_id
        ).exists():
            raise BadRequestError("subscription already exists")
        row = entities.TenantApplication.objects.create(
            tenant_id=tenant_id,
            client_id=client_id,
            status=1,
            expire_time=expire_time,
        )
        row.refresh_from_db()  # db_default（id/created_at）PG 侧回读
        return _app_row(row)

    def update(
        self,
        tenant_id: uuid.UUID,
        client_id: str,
        body: dict[str, object] | None,
    ) -> dict[str, object]:
        if not isinstance(body, dict):
            raise BadRequestError("Invalid body: JSON object required")
        row = _locate(tenant_id, client_id)
        updates: dict[str, object] = {}
        if "status" in body:
            updates["status"] = _normalize_status(body["status"])
        if "expireTime" in body:
            updates["expire_time"] = _parse_expire_time(body["expireTime"])
        if updates:
            for field, value in updates.items():
                setattr(row, field, value)
            row.save(update_fields=list(updates.keys()))
        return _app_row(row)

    def remove(self, tenant_id: uuid.UUID, client_id: str) -> None:
        _locate(tenant_id, client_id).delete()


def _normalize_status(value: object) -> int:
    """oracle normalizeStatus 镜像：数字透传；别名归一；表外 → 400。"""
    if isinstance(value, bool):
        raise BadRequestError("invalid status")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        alias = _STATUS_ALIASES.get(value.strip().lower())
        if alias is not None:
            return alias
    raise BadRequestError("invalid status")
