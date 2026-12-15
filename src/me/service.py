"""me 域 service —— nextjs 参考实现（oracle，REQ-2026-046）全镜像（切片批 T4）。

- whoami（route.ts /me 镜像）：Bearer 主体（Principal）；sys_user 不存在 404
  NOT_FOUND；memberships = active（status=1）行 + roleIds 真值链
  tenant_member_role ⨝ sys_role（2026-09-12 四方对齐：不按 sys_role.tenant_id
  过滤——跨租户域链接是合法行，过滤会吞成 []）；email null → 键省略（oracle
  `email ?? undefined`，禁空串兜底）；currentTenantId = JWT claim ?? 首条 active
  membership ?? 键省略。
- list_my_tenants（route.ts /me/tenants 镜像）：TenantMembership 数组，只出
  active 行。
- switch（route.ts /me/tenants/:tenantId/switch 镜像）：membership 缺失或
  status≠1 → 404（不存在/非成员同面，msw/springboot 语义）；无状态签发不写库
  （CT me-switch.test.ts：无失效面无 teardown）；accessToken 本地 mint HS256
  （T2/T3 同构 claims {sub, tenant_id, iat, exp, iss, aud}）；refreshToken =
  refresh-<sub>-<epoch_ms>（oracle 形状）；expiresAt = now+1h ISO ms Z。
- menus（route.ts /me/menus 全镜像）：active memberships → roles →
  sys_role_menu 授权集 → 授权集 ∪ 祖先闭包（未授权祖先作容器进树，未授权菜单
  本身不出现）；遍历所有 active oauthClient 按 clientId 分组，无可见根的 app
  不占位；根 parent_id 全零哨兵归一 null；type smallint 1/2 → directory/menu，
  其余 button；**节点字段是 title 非 name**（家族跨栈映射漂移先例）。
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, cast

import jwt as pyjwt
from django.conf import settings as dj_settings
from django.utils import timezone

from authn.errors import NotFoundError

if TYPE_CHECKING:
    # 仓内模块短名（src 上 sys.path，authn/oauth/me 同一 idiom）；Principal 走
    # 长名 saas_identity_platform_django.auth 会与短名 auth 双身份撞 mypy
    # 「Source file found twice」（仓身份包 mypy 双身份坑，lab 先例同族）
    from auth import Principal

    from entities.models import SysMenu, TenantMember

# PG 根菜单的 parent_id 哨兵（sys_menu.parent_id notNull default 全零 UUID）
ROOT_PARENT_SENTINEL = uuid.UUID("00000000-0000-0000-0000-000000000000")

_MEMBER_STATUS = {1: "active", 2: "invited", 3: "suspended"}
_MENU_TYPES = {1: "directory", 2: "menu"}


def _member_status(value: int) -> str:
    """tenant_member.status dict（rails/laravel Dicts::memberStatus 镜像）。"""
    return _MEMBER_STATUS.get(int(value), "disabled")


def _iso_ms(value: datetime) -> str:
    """toISOString 形状（ms 精度 + Z）；Django 返回 TIME_ZONE aware → UTC。"""
    utc = value.astimezone(UTC)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def _menu_type(value: int) -> str:
    return _MENU_TYPES.get(int(value), "button")


def _role_ids_of(member_id: uuid.UUID) -> list[str]:
    """roleIds 真值链：tenant_member_role ⨝ sys_role（oracle
    getMemberRoleIdsBatch 同构；tenantId 不参与过滤，跨域链接是合法行）。
    junction 双 bare PK——查询只走 member_id 单列 filter，禁信 .pk。"""
    from entities import models as entities

    rows = (
        entities.TenantMemberRole.objects.filter(member_id=member_id)
        .order_by("role_id")
        .values_list("role_id", flat=True)
    )
    return [str(row) for row in rows]


class MeService:
    """me 域编排（view 层消费模块单例）。"""

    def whoami(self, principal: Principal) -> dict[str, object]:
        from entities import models as entities

        user = entities.SysUser.objects.filter(id=principal.id).first()
        if user is None:
            raise NotFoundError("User not found")
        memberships = entities.TenantMember.objects.filter(user_id=principal.id, status=1).order_by(
            "created_at", "id"
        )
        current_tenant_id: uuid.UUID | None = principal.tenant_id
        if current_tenant_id is None:
            first = memberships.first()
            if first is not None:
                current_tenant_id = first.tenant_id
        payload: dict[str, object] = {
            "id": str(user.id),
            "memberships": [self._membership_row(member) for member in memberships],
        }
        # oracle `email ?? undefined`：null → 键省略（禁空串兜底）
        if user.email is not None:
            payload["email"] = user.email
        if current_tenant_id is not None:
            payload["currentTenantId"] = str(current_tenant_id)
        return payload

    def list_my_tenants(self, principal: Principal) -> list[dict[str, object]]:
        from entities import models as entities

        memberships = entities.TenantMember.objects.filter(user_id=principal.id, status=1).order_by(
            "created_at", "id"
        )
        return [self._membership_row(member) for member in memberships]

    def switch(self, principal: Principal, tenant_id: uuid.UUID) -> dict[str, object]:
        from entities import models as entities

        member = entities.TenantMember.objects.filter(
            user_id=principal.id, tenant_id=tenant_id
        ).first()
        if member is None or member.status != 1:
            raise NotFoundError("tenant 不存在或不是该租户成员")
        now = int(time.time())
        claims: dict[str, object] = {
            "sub": str(principal.id),
            "tenant_id": str(tenant_id),
            "iat": now,
            "exp": now + dj_settings.JWT_TTL_SECONDS,
            "iss": dj_settings.JWT_ISSUER,
            "aud": dj_settings.JWT_AUDIENCE,
        }
        return {
            "accessToken": pyjwt.encode(claims, dj_settings.JWT_SIGNING_KEY, algorithm="HS256"),
            "refreshToken": f"refresh-{principal.id}-{int(time.time() * 1000)}",
            "expiresAt": _iso_ms(timezone.now() + timedelta(hours=1)),
            "tenantId": str(tenant_id),
        }

    def menus(self, principal: Principal) -> dict[str, list[dict[str, object]]]:
        from entities import models as entities

        member_ids = list(
            entities.TenantMember.objects.filter(user_id=principal.id, status=1)
            .order_by("created_at")
            .values_list("id", flat=True)
        )
        allowed: set[uuid.UUID] = set()
        if member_ids:
            role_ids = set(
                entities.TenantMemberRole.objects.filter(member_id__in=member_ids).values_list(
                    "role_id", flat=True
                )
            )
            if role_ids:
                allowed = set(
                    entities.SysRoleMenu.objects.filter(role_id__in=role_ids).values_list(
                        "menu_id", flat=True
                    )
                )
        active_clients = list(
            entities.OauthClient.objects.filter(status=1)
            .order_by("client_id")
            .values_list("client_id", flat=True)
        )
        all_rows = list(entities.SysMenu.objects.filter(status=1).order_by("sort_order", "title"))
        # 授权集 ∪ 祖先闭包：从授权菜单出发沿 parent_id 向上收未授权祖先作容器；
        # 未授权菜单本身不进树（oracle included-set 同构）
        by_id = {row.id: row for row in all_rows}
        included: set[uuid.UUID] = set()
        for menu_id in allowed:
            cur = by_id.get(menu_id)
            while cur is not None and cur.id not in included:
                included.add(cur.id)
                if cur.parent_id and cur.parent_id != ROOT_PARENT_SENTINEL:
                    cur = by_id.get(cur.parent_id)
                else:
                    cur = None
        result: dict[str, list[dict[str, object]]] = {}
        for client_id in active_clients:
            by_parent: dict[str | None, list[dict[str, object]]] = {}
            for row in all_rows:
                if row.client_id != client_id or row.id not in included:
                    continue
                key: str | None
                if not row.parent_id or row.parent_id == ROOT_PARENT_SENTINEL:
                    key = None
                else:
                    key = str(row.parent_id)
                by_parent.setdefault(key, []).append(self._menu_node(row))
            roots = by_parent.get(None) or []
            # 只有该 app 下确有可见根节点才占位（授权集为空 → 无任何 app 分组）
            if roots:
                result[str(client_id)] = self._build_children(by_parent, None)
        return result

    def _build_children(
        self,
        by_parent: dict[str | None, list[dict[str, object]]],
        parent_key: str | None,
    ) -> list[dict[str, object]]:
        return [
            {**node, "children": self._build_children(by_parent, cast(str, node["id"]))}
            for node in by_parent.get(parent_key, [])
        ]

    def _menu_node(self, row: SysMenu) -> dict[str, object]:
        """EffectiveMenuNode 组装（title 非 name；path/icon null 归一，oracle
        `m.path ?? null` 同构）。"""
        return {
            "id": str(row.id),
            "clientId": row.client_id,
            "parentId": None if row.parent_id == ROOT_PARENT_SENTINEL else str(row.parent_id),
            "title": row.title,
            "type": _menu_type(row.type),
            "path": row.path,
            "icon": row.icon,
            "sortOrder": row.sort_order,
        }

    def _membership_row(self, member: TenantMember) -> dict[str, object]:
        return {
            "id": str(member.id),
            "userId": str(member.user_id),
            "tenantId": str(member.tenant_id),
            "roleIds": _role_ids_of(member.id),
            "status": _member_status(member.status),
            "joinedAt": _iso_ms(member.created_at),
        }
