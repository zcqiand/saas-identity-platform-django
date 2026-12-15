"""client_menus domain service (M04.F04.I01-I07, slice batch T7).

Contract SSOT: shared emit openapi client-menus.tsp + CT
tests/client-menus-write.test.ts black-box arbitration; implementation
mirrors the nextjs oracle (REQ-2026-046):
- list: flat Menu[] (no page wrapper), ordered sort_order asc, title asc;
  clientId path param resolves via oauth_client.id UUID OR client_id string
  (oracle resolveClientRow dual-form); miss -> 404 App not found
- create: title required min2/max64 (oracle zod); type alias normalized to
  smallint (directory=1/menu=2/other button=3); parentId nullable with
  zero-UUID sentinel top level; sortOrder default 0; status default 1
- detail/patch: addressed by sys_menu.id UUID only (path clientId ignored,
  oracle same); patch applies known keys only (zod strip; CT I53 sends
  pre-pivot `name` key -> empty patch -> return existing row 200); empty
  patch short-circuit (oracle only-existing short-circuit)
- parent move: parentId nullable -> zero-UUID sentinel; response echoes
  parentId + status as text alias (oracle statusFromSmallint canonical)
- reorder: orderedMenuIds required list of uuid strings -> sort_order by
  array index; returns full client menu list (new order)
- delete: 204; repeat -> 404
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from authn.errors import BadRequestError, NotFoundError

if TYPE_CHECKING:
    from entities.models import OauthClient, SysMenu

ZERO_UUID = "00000000-0000-0000-0000-000000000000"
# oracle client-resolver.ts UUID_RE verbatim (case-insensitive hyphenated form)
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE
)
_TYPE_TO_SMALLINT = {"directory": 1, "menu": 2, "button": 3}
_STATUS_ALIASES = {"active": 1, "disabled": 0}


def _iso_ms(value: datetime) -> str:
    utc = value.astimezone(UTC)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def _resolve_client(client_id: str) -> OauthClient:
    """oracle resolveClientRow mirror (client-resolver.ts): path param may be
    oauth_client.id UUID or client_id code string; dispatch by the oracle's
    8-4-4-4-12 hyphenated UUID_RE, NOT uuid.UUID (which would swallow bare
    32-hex codes). sys_menu.client_id stores the code-form value. Miss -> 404."""
    from entities import models as entities

    if _UUID_RE.match(client_id):
        row = entities.OauthClient.objects.filter(id=uuid.UUID(client_id)).first()
    else:
        row = entities.OauthClient.objects.filter(client_id=client_id).first()
    if row is None:
        raise NotFoundError("App not found")
    return row


def _locate(menu_id: uuid.UUID) -> SysMenu:
    from entities import models as entities

    row = entities.SysMenu.objects.filter(id=menu_id).first()
    if row is None:
        raise NotFoundError("Menu not found")
    return row


def _menu_row(row: SysMenu, *, status_text: bool = False) -> dict[str, object]:
    """SysMenu 12-key row. status: raw smallint for list/create/detail/update
    (oracle passes number through); parent/reorder return text alias
    (oracle statusFromSmallint canonical)."""
    status: object = row.status
    if status_text:
        status = "active" if row.status == 1 else "disabled"
    return {
        "id": str(row.id),
        "clientId": row.client_id,
        "parentId": str(row.parent_id),
        "title": row.title,
        "type": _type_from_smallint(row.type),
        "path": row.path,
        "component": row.component,
        "perms": row.perms,
        "icon": row.icon,
        "sortOrder": row.sort_order,
        "status": status,
        "createdAt": _iso_ms(row.created_at),
    }


def _type_to_smallint(value: object) -> int:
    if value is None:
        return 3  # oracle: type undefined -> button
    if isinstance(value, str) and value in _TYPE_TO_SMALLINT:
        return _TYPE_TO_SMALLINT[value]
    raise BadRequestError("Invalid body: type must be directory|menu|button")


def _type_from_smallint(value: int) -> str:
    if value == 1:
        return "directory"
    if value == 2:
        return "menu"
    return "button"


def _status_to_smallint(value: object) -> int | None:
    """oracle zod union mirror: 0|1|active|disabled only; else None -> caller 400
    (arbitrary-int passthrough retired, review round 1 Minor #2)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and value in (0, 1):
        return value
    if isinstance(value, str) and value in _STATUS_ALIASES:
        return _STATUS_ALIASES[value]
    return None


def _optional_str(body: dict[str, object], key: str) -> str | None:
    value = body.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise BadRequestError(f"Invalid body: {key} must be string")
    return value


def _optional_int(body: dict[str, object], key: str) -> int | None:
    value = body.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise BadRequestError(f"Invalid body: {key} must be int")
    return value


def _menu_list_items(client: OauthClient, *, status_text: bool = False) -> list[dict[str, object]]:
    from entities import models as entities

    queryset = entities.SysMenu.objects.filter(client_id=client.client_id).order_by(
        "sort_order", "title"
    )
    return [_menu_row(row, status_text=status_text) for row in queryset]


class ClientMenusService:
    """client_menus domain orchestration (view layer consumes module singleton)."""

    def list_menus(self, client_id: str) -> list[dict[str, object]]:
        client = _resolve_client(client_id)
        return _menu_list_items(client)

    def create_menu(self, client_id: str, body: dict[str, object] | None) -> dict[str, object]:
        from entities import models as entities

        client = _resolve_client(client_id)
        if not isinstance(body, dict):
            raise BadRequestError("Invalid body: JSON object required")
        title = body.get("title")
        if not isinstance(title, str) or not (2 <= len(title) <= 64):
            raise BadRequestError("Invalid body: title required (2..64)")
        menu_type = _type_to_smallint(body.get("type"))
        sort_order = _optional_int(body, "sortOrder")
        status = 1
        if "status" in body:
            raw_status = _status_to_smallint(body["status"])
            if raw_status is None:
                raise BadRequestError("Invalid body: status must be 0|1|active|disabled")
            status = raw_status
        parent_raw = body.get("parentId")
        parent_id = ZERO_UUID
        if parent_raw is not None:
            if not isinstance(parent_raw, str) or not _is_uuid(parent_raw):
                raise BadRequestError("Invalid body: parentId must be uuid or null")
            parent_id = parent_raw
        row = entities.SysMenu.objects.create(
            client_id=client.client_id,
            parent_id=parent_id,
            title=title,
            type=menu_type,
            path=_optional_str(body, "path"),
            icon=_optional_str(body, "icon"),
            sort_order=sort_order if sort_order is not None else 0,
            status=status,
        )
        row.refresh_from_db()  # db_default (id/created_at/parent_id) PG read-back
        return _menu_row(row)

    def get_menu(self, menu_id: uuid.UUID) -> dict[str, object]:
        return _menu_row(_locate(menu_id))

    def update_menu(self, menu_id: uuid.UUID, body: dict[str, object] | None) -> dict[str, object]:
        if not isinstance(body, dict):
            raise BadRequestError("Invalid body: JSON object required")
        row = _locate(menu_id)
        patch: dict[str, object] = {}
        if "parentId" in body:
            raw = body["parentId"]
            if raw is None:
                patch["parent_id"] = ZERO_UUID
            elif isinstance(raw, str) and _is_uuid(raw):
                patch["parent_id"] = raw
            else:
                raise BadRequestError("Invalid body: parentId must be uuid or null")
        if "title" in body:
            title = body["title"]
            if not isinstance(title, str) or not (2 <= len(title) <= 64):
                raise BadRequestError("Invalid body: title required (2..64)")
            patch["title"] = title
        for key, field in (("path", "path"), ("icon", "icon")):
            if key in body:
                patch[field] = _optional_str(body, key)
        if "type" in body:
            patch["type"] = _type_to_smallint(body["type"])
        if "sortOrder" in body:
            value = _optional_int(body, "sortOrder")
            if value is None:
                raise BadRequestError("Invalid body: sortOrder must be int")
            patch["sort_order"] = value
        if "status" in body:
            status = _status_to_smallint(body["status"])
            if status is None:
                raise BadRequestError("Invalid body: status must be 0|1|active|disabled")
            patch["status"] = status
        if not patch:
            return _menu_row(row)  # oracle: unknown keys stripped -> empty patch
        for field, row_value in patch.items():
            setattr(row, field, row_value)
        row.save(update_fields=list(patch.keys()))
        return _menu_row(row)

    def move_menu(self, menu_id: uuid.UUID, body: dict[str, object] | None) -> dict[str, object]:
        if not isinstance(body, dict):
            raise BadRequestError("Invalid body: JSON object required")
        row = _locate(menu_id)
        raw = body.get("parentId")
        if raw is None:
            row.parent_id = uuid.UUID(ZERO_UUID)
        elif isinstance(raw, str) and _is_uuid(raw):
            row.parent_id = uuid.UUID(raw)
        else:
            raise BadRequestError("Invalid body: parentId must be uuid or null")
        row.save(update_fields=["parent_id"])
        return _menu_row(row, status_text=True)

    def reorder_menus(
        self, client_id: str, _menu_id: uuid.UUID, body: dict[str, object] | None
    ) -> list[dict[str, object]]:
        from entities import models as entities

        client = _resolve_client(client_id)
        if not isinstance(body, dict):
            raise BadRequestError("Invalid body: JSON object required")
        raw_ids = body.get("orderedMenuIds")
        if not isinstance(raw_ids, list):
            raise BadRequestError("Invalid body: orderedMenuIds required")
        ordered: list[str] = []
        for item in raw_ids:
            if not isinstance(item, str) or not _is_uuid(item):
                raise BadRequestError("Invalid body: orderedMenuIds must be uuid list")
            ordered.append(item)
        for index, target_id in enumerate(ordered):
            entities.SysMenu.objects.filter(id=target_id).update(sort_order=index)
        return _menu_list_items(client, status_text=True)

    def delete_menu(self, menu_id: uuid.UUID) -> None:
        _locate(menu_id).delete()


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True
