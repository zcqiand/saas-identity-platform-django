"""租户越权守卫 —— rails TenantGuard.verify_path_tenant! 家族镜像（切片批 T5 公共 seam）。

path tenantId ≠ JWT tenant_id claim → 403 FORBIDDEN（AccessDeniedError，家族信封）。
review focus 裁定采 rails 语义（nextjs 同位是 401，CT 不探 mismatch 面——取更严的
403，与 rails TenantGuard 对齐，me/roles/members 域共用）。
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from authn.errors import AccessDeniedError

if TYPE_CHECKING:
    # 短名 idiom（长名与短名 auth 双身份撞 mypy「Source file found twice」）
    from auth import Principal


def verify_path_tenant(principal: Principal, tenant_id: uuid.UUID) -> None:
    """JWT tenant_id claim 与 path tenantId 不一致即拒（rails TenantGuard 镜像）。"""
    if principal.tenant_id != tenant_id:
        raise AccessDeniedError("tenant mismatch")
