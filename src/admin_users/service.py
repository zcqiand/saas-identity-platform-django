"""admin_users 域 service —— 1 op（M01.F05.I01，切片批 T6）。

契约 SSOT：shared admin-users.tsp（op 级 @doc 分页 0 基）+ CT
admin-users-search.test.ts（比对面收窄 nextjs/springboot；本域按 nextjs oracle
REQ-2026-046 镜像，CT 扩回时即仲裁面）：
- list：query contains 匹配 username/email（ilike 大小写不敏感），缺省列全量；
  分页 0 基缺省 0 / pageSize 缺省 20 上限 100；created_at DESC；
  wrapper {items,page,pageSize,total}
- 行 = SysUser 7 键（id/username/email/mobile/status/createdAt/updatedAt），
  契约 SysUser 无 password 字段——凭据不外泄；status 字符串映射
  （oracle sysUserStatusFromSmallint：2=invited / 0=disabled / 其余 active）
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from django.db.models import Q

if TYPE_CHECKING:
    from entities.models import SysUser

_SYS_USER_STATUS = {2: "invited", 0: "disabled"}


def _iso_ms(value: datetime) -> str:
    """toISOString 形状（ms 精度 + Z）；TIME_ZONE aware → UTC。"""
    utc = value.astimezone(UTC)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def _user_status(value: int) -> str:
    """oracle sysUserStatusFromSmallint 镜像（家族约定 1=active/2=invited/0=disabled）。"""
    return _SYS_USER_STATUS.get(value, "active")


def _user_row(user: SysUser) -> dict[str, object]:
    return {
        "id": str(user.id),
        "username": user.username,
        "email": user.email,
        "mobile": user.mobile,
        "status": _user_status(user.status),
        "createdAt": _iso_ms(user.created_at),
        "updatedAt": _iso_ms(user.updated_at),
    }


class AdminUsersService:
    """admin_users 域编排（view 层消费模块单例）。"""

    def list_users(self, query: str, page: int, page_size: int) -> dict[str, object]:
        from entities import models as entities

        queryset = entities.SysUser.objects.order_by("-created_at")
        if query:
            queryset = queryset.filter(Q(username__icontains=query) | Q(email__icontains=query))
        total = queryset.count()
        rows = list(queryset[page * page_size : (page + 1) * page_size])
        return {
            "items": [_user_row(row) for row in rows],
            "page": page,
            "pageSize": page_size,
            "total": total,
        }
