"""admin_clients 域 service —— 6 op（M04.F01.I01-I05 / M04.F02.I01，切片批 T6）。

契约 SSOT：shared emit openapi admin-clients.tsp + CT admin-clients-write.test.ts
黑盒仲裁；实现按 nextjs oracle（REQ-2026-046）全镜像：
- list：分页 0 基缺省 0 / pageSize 缺省 20 上限 100；created_at DESC；
  wrapper {items,page,pageSize,total}；status smallint 数字透传
- create：clientId/clientName/redirectUris/grantTypes 必填 min1（oracle zod 镜像；
  clientSecret 契约面 required 但 oracle 收宽 optional——缺省落 dev-placeholder-hash）；
  clientId 平台唯一（DB 层）→ 409 CONFLICT；validity 缺省 3600/86400（oracle 应用层
  默认，非 DB DEFAULT 7200/2592000）；响应 status=1 数字、密钥不回明文
- detail/patch：寻址=client_id 业务字符串列（非 UUID id）；miss → 404 NOT_FOUND；
  **status 出参形状分叉是 oracle 正典**：detail/update 回字符串（statusFromSmallint：
  1=active 其余 disabled），list/create/setStatus 回 smallint 数字
- patch：只应用提供的键（clientName min1 / redirectUris / scopes / grantTypes /
  autoApprove / accessTokenValidity / refreshTokenValidity / status），空 patch
  原样返回（oracle only-updatedAt 短路）
- setStatus：status 数字/别名归一 smallint 落库；响应数字；miss → 404
- delete：行删（下游 FK DB 级 cascade 家族口径）；重复删 → 404
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from django.db import IntegrityError, transaction
from django.utils import timezone

from authn.errors import BadRequestError, ConflictError, NotFoundError

if TYPE_CHECKING:
    from entities.models import OauthClient

_STATUS_ALIASES = {"active": 1, "disabled": 0}

# oracle 应用层默认（rails positive_or 同值；DB DEFAULT 是 7200/2592000 不用）
DEFAULT_ACCESS_TOKEN_VALIDITY = 3600
DEFAULT_REFRESH_TOKEN_VALIDITY = 86400
SECRET_PLACEHOLDER = "dev-placeholder-hash"

REQUIRED_CREATE_FIELDS = ("clientId", "clientName", "redirectUris", "grantTypes")


def _iso_ms(value: datetime) -> str:
    """toISOString 形状（ms 精度 + Z）；TIME_ZONE aware → UTC。"""
    utc = value.astimezone(UTC)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def _required_str(body: dict[str, object], key: str) -> str:
    value = body.get(key)
    if not isinstance(value, str) or len(value) < 1:
        raise BadRequestError(f"Invalid body: {key} required (min 1)")
    return value


def _optional_str(body: dict[str, object], key: str) -> str | None:
    value = body.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise BadRequestError(f"Invalid body: {key} must be string")
    return value


def _optional_bool(body: dict[str, object], key: str) -> bool | None:
    value = body.get(key)
    if value is None:
        return None
    if not isinstance(value, bool):
        raise BadRequestError(f"Invalid body: {key} must be boolean")
    return value


def _optional_int(body: dict[str, object], key: str) -> int | None:
    value = body.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise BadRequestError(f"Invalid body: {key} must be int")
    return value


def _status_to_smallint(value: object) -> int | None:
    """数字直传；"active"/"disabled" 别名归一（oracle statusToSmallint 镜像）。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value in _STATUS_ALIASES:
        return _STATUS_ALIASES[value]
    return None


def _status_from_smallint(value: int) -> str:
    return "active" if value == 1 else "disabled"


def _client_row(client: OauthClient, *, status_text: bool) -> dict[str, object]:
    """OAuthClient 12 键；status_text=True 时回字符串（oracle detail/patch 正典）。"""
    status: object = _status_from_smallint(client.status) if status_text else client.status
    return {
        "id": str(client.id),
        "clientId": client.client_id,
        "clientName": client.client_name,
        "grantTypes": client.grant_types,
        "redirectUris": client.redirect_uris,
        "scopes": client.scopes,
        "accessTokenValidity": client.access_token_validity,
        "refreshTokenValidity": client.refresh_token_validity,
        "autoApprove": client.auto_approve,
        "status": status,
        "createdAt": _iso_ms(client.created_at),
        "updatedAt": _iso_ms(client.updated_at),
    }


def _locate(client_id: str) -> OauthClient:
    """SSOT 寻址契约：path clientId = oauth_client.client_id 字符串列（非 UUID id）。"""
    from entities import models as entities

    row = entities.OauthClient.objects.filter(client_id=client_id).first()
    if row is None:
        raise NotFoundError("App not found")
    return row


class AdminClientsService:
    """admin_clients 域编排（view 层消费模块单例）。"""

    def list_clients(self, page: int, page_size: int) -> dict[str, object]:
        from entities import models as entities

        queryset = entities.OauthClient.objects.order_by("-created_at")
        total = queryset.count()
        rows = list(queryset[page * page_size : (page + 1) * page_size])
        return {
            "items": [_client_row(row, status_text=False) for row in rows],
            "page": page,
            "pageSize": page_size,
            "total": total,
        }

    def create_client(self, body: dict[str, object] | None) -> dict[str, object]:
        from entities import models as entities

        if not isinstance(body, dict):
            raise BadRequestError("Invalid body: JSON object required")
        for key in REQUIRED_CREATE_FIELDS:
            _required_str(body, key)
        scopes = _optional_str(body, "scopes")
        auto_approve = _optional_bool(body, "autoApprove")
        access_validity = _optional_int(body, "accessTokenValidity")
        refresh_validity = _optional_int(body, "refreshTokenValidity")
        status = 1
        if "status" in body:
            raw = _status_to_smallint(body["status"])
            if raw is None:
                raise BadRequestError("Invalid body: status must be 0|1|active|disabled")
            status = raw
        secret = _optional_str(body, "clientSecret")
        try:
            with transaction.atomic():
                row = entities.OauthClient.objects.create(
                    client_id=_required_str(body, "clientId"),
                    client_name=_required_str(body, "clientName"),
                    client_secret=(
                        f"plain:{_optional_str(body, 'clientSecret')}"
                        if secret is not None
                        else SECRET_PLACEHOLDER
                    ),
                    grant_types=_required_str(body, "grantTypes"),
                    redirect_uris=_required_str(body, "redirectUris"),
                    scopes=scopes,
                    access_token_validity=(
                        access_validity
                        if access_validity is not None
                        else DEFAULT_ACCESS_TOKEN_VALIDITY
                    ),
                    refresh_token_validity=(
                        refresh_validity
                        if refresh_validity is not None
                        else DEFAULT_REFRESH_TOKEN_VALIDITY
                    ),
                    auto_approve=auto_approve if auto_approve is not None else False,
                    status=status,
                )
        except IntegrityError:
            raise ConflictError("ClientId already exists") from None
        row.refresh_from_db()  # db_default（id/created_at/updated_at）PG 侧回读
        return _client_row(row, status_text=False)

    def get_client(self, client_id: str) -> dict[str, object]:
        return _client_row(_locate(client_id), status_text=True)

    def patch_client(self, client_id: str, body: dict[str, object] | None) -> dict[str, object]:
        if not isinstance(body, dict):
            raise BadRequestError("Invalid body: JSON object required")
        row = _locate(client_id)
        patch: dict[str, object] = {}
        if "clientName" in body:
            patch["client_name"] = _required_str(body, "clientName")
        for key, field in (
            ("redirectUris", "redirect_uris"),
            ("scopes", "scopes"),
            ("grantTypes", "grant_types"),
        ):
            if key in body:
                patch[field] = _optional_str(body, key)
        if "autoApprove" in body:
            approved = _optional_bool(body, "autoApprove")
            if approved is None:
                raise BadRequestError("Invalid body: autoApprove must be boolean")
            patch["auto_approve"] = approved
        for key, field in (
            ("accessTokenValidity", "access_token_validity"),
            ("refreshTokenValidity", "refresh_token_validity"),
        ):
            if key in body:
                validity = _optional_int(body, key)
                if validity is None:
                    raise BadRequestError(f"Invalid body: {key} must be int")
                patch[field] = validity
        if "status" in body:
            raw = _status_to_smallint(body["status"])
            if raw is None:
                raise BadRequestError("Invalid body: status must be 0|1|active|disabled")
            patch["status"] = raw
        if not patch:
            return _client_row(row, status_text=True)  # oracle only-updatedAt short-circuit
        patch["updated_at"] = timezone.now()
        for field, updated in patch.items():
            setattr(row, field, updated)
        row.save(update_fields=list(patch.keys()))
        return _client_row(row, status_text=True)

    def set_client_status(
        self, client_id: str, body: dict[str, object] | None
    ) -> dict[str, object]:
        if not isinstance(body, dict):
            raise BadRequestError("Invalid body: JSON object required")
        if "status" not in body:
            raise BadRequestError("Invalid body: status required")
        raw = _status_to_smallint(body["status"])
        if raw is None:
            raise BadRequestError("Invalid body: status must be 0|1|active|disabled")
        row = _locate(client_id)
        row.status = raw
        row.updated_at = timezone.now()
        row.save(update_fields=["status", "updated_at"])
        return _client_row(row, status_text=False)

    def delete_client(self, client_id: str) -> None:
        _locate(client_id).delete()
