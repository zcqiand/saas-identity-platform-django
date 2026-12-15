"""authn 域 seam 状态 —— saas IdP 客户端的注入口（测试 fake / 生产 Http 实现）。

测试经 ``set_saas_client(fake)`` 挂缝、``reset_saas_client()`` 摘缝（lab-django
authn.state 同款）；生产路径惰性构造 ``HttpSaasIdpClient(settings.SAAS_BASE_URL)``。
"""

from __future__ import annotations

import threading

from django.conf import settings as dj_settings

from authn.saas_client import HttpSaasIdpClient, SaasIdpClient

_lock = threading.Lock()
_override: SaasIdpClient | None = None
_production: HttpSaasIdpClient | None = None


def saas_client() -> SaasIdpClient:
    """取当前 seam：测试 override 优先，否则惰性构造生产实现。"""
    global _production
    with _lock:
        if _override is not None:
            return _override
        if _production is None:
            _production = HttpSaasIdpClient(base_url=dj_settings.SAAS_BASE_URL)
        return _production


def set_saas_client(client: SaasIdpClient) -> None:
    """挂缝（测试注 fake；非线程安全写入走锁）。"""
    global _override
    with _lock:
        _override = client


def reset_saas_client() -> None:
    """摘缝（清 override 与惰性生产实例，测试收尾恢复真态）。"""
    global _override, _production
    with _lock:
        _override = None
        _production = None
