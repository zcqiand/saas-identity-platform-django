"""分页参数解析单源 —— saas 家族 0 基语义（切片批 T7 合并：原 4 处逐字复用收编
tenant_roles / tenant_members / admin_clients / admin_users；新域
tenant_applications / client_menus 直接消费本模块）。

行为零变化：page 0 基缺省 0；pageSize 缺省 20，上限 100，下限 1。
"""

from __future__ import annotations

from rest_framework.request import Request


def page_params(request: Request) -> tuple[int, int]:
    """(page, pageSize) 解析：page 0 基缺省 0 / pageSize 缺省 20 上限 100。"""
    try:
        page = int(request.query_params.get("page", "0"))
    except ValueError:
        page = 0
    try:
        page_size = int(request.query_params.get("pageSize", "20"))
    except ValueError:
        page_size = 0
    return max(0, page), max(1, min(page_size, 100))
