"""URL 路由 —— SaaS 多租户多应用身份平台 Django 版（saas-identity-platform-django）。

按 shared 契约生成物挂载端点（suite-hard-rules §4，禁止手写与契约漂移的路由）；
tests/test_route_parity.py 双向守卫（缺端点红 + 私端点红）。
"""

from __future__ import annotations

from django.urls import URLPattern, URLResolver, include, path

from infra import views as infra_views

urlpatterns: list[URLPattern | URLResolver] = [
    # /health 家族探活（rails 同款：根路径匿名，contract-test healthcheck 目标；
    # infra 面不进 manifest，route parity allowlist 放行）
    path("health", infra_views.health),
    path("api/v1/", include("tenants.urls")),
    # auth 2 op（M01.F04.I01/I06）—— authn 域（恒真链 seam）
    path("api/v1/", include("authn.urls")),
    # oauth 2 op（M04.F03.I01/I02）—— oauth 域（rails app/services/oauth 全镜像）
    path("api/v1/", include("oauth.urls")),
    # me 4 op（M01.F01.I01 / M01.F03.I01/I02 / M04.F04.I08）—— me 域（nextjs oracle 全镜像）
    path("api/v1/", include("me.urls")),
    # tenant-roles 5 op + role-menus 3 op + tenant-members 7 op（切片批 T5，
    # CT tenant-* 七文件域簇；rails/nextjs 正典镜像）
    path("api/v1/", include("tenant_roles.urls")),
    path("api/v1/", include("tenant_role_menus.urls")),
    path("api/v1/", include("tenant_members.urls")),
    # admin_clients 6 op（M04.F01.I01-I05 / M04.F02.I01）+ admin_users 1 op
    # （M01.F05.I01）—— admin 面（切片批 T6，CT admin-clients-write/
    # admin-users-search 域簇；nextjs oracle 正典镜像）
    path("api/v1/", include("admin_clients.urls")),
    path("api/v1/", include("admin_users.urls")),
    # tenant_applications 4 op（M00.F05.I01-I04）+ client_menus 7 op
    # （M04.F04.I01-I07）+ apps_public 1 op（M04.F01.I06）—— 切片批 T7
    # （CT tenant-applications / client-menus-write / apps-public 域簇；
    # nextjs oracle 正典镜像 + CT 钉死档位优先）
    path("api/v1/", include("tenant_applications.urls")),
    path("api/v1/", include("client_menus.urls")),
    path("api/v1/", include("apps_public.urls")),
]
