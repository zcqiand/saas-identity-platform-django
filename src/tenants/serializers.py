"""serializer 从生成 DTO 变换（design-codegen.md 方案 B：contract DTO 区为形状真源）。

status 走 smallint <-> TenantStatus 枚举映射（两态正典 2026-12-05 人裁：
DB 1=active / 0=suspended，弃 1/2 制；契约字符串 active|suspended 不变）。
"""

from __future__ import annotations

from rest_framework import serializers

from tenants.models import Tenant

STATUS_TO_SMALLINT: dict[str, int] = {"active": 1, "suspended": 0}


def status_from_smallint(status: int) -> str:
    """两态正典（2026-12-05 人裁）：1=active，其余（0 及存量 2/3 老行）一律 suspended。"""
    return "active" if status == 1 else "suspended"


class TenantSerializer(serializers.Serializer[Tenant]):
    """契约 Tenant DTO（id/tenantKey/name/status/createdAt/updatedAt）。"""

    id = serializers.UUIDField(read_only=True)
    tenantKey = serializers.CharField(source="tenant_key", read_only=True)  # noqa: N815
    name = serializers.CharField(read_only=True)
    status = serializers.SerializerMethodField()
    createdAt = serializers.DateTimeField(source="created_at", read_only=True)  # noqa: N815
    updatedAt = serializers.DateTimeField(source="updated_at", read_only=True)  # noqa: N815

    def get_status(self, obj: Tenant) -> str:
        return status_from_smallint(obj.status)


class TenantCreateSerializer(serializers.Serializer[dict[str, str]]):
    """契约 CreateTenantRequest（required: tenantKey/name——「绑定初始管理员」不在契约面）。"""

    tenantKey = serializers.CharField(source="tenant_key", max_length=64)  # noqa: N815
    name = serializers.CharField(max_length=128)


class TenantUpdateSerializer(serializers.Serializer[dict[str, object]]):
    """契约 UpdateTenantRequest（nextjs oracle UpdateTenantBody zod 全镜像）。

    name min2/max128、tenantKey min2/max64、status 两态正典枚举 active|suspended；
    未知键 DRF 静默剥离（zod strip 同语义）；全 optional。
    """

    name = serializers.CharField(min_length=2, max_length=128, required=False)
    tenantKey = serializers.CharField(  # noqa: N815
        source="tenant_key", min_length=2, max_length=64, required=False
    )
    status = serializers.ChoiceField(choices=("active", "suspended"), required=False)
