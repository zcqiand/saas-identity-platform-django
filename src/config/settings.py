"""Django settings —— SaaS 多租户多应用身份平台 Django 版（saas-identity-platform-django）。

fail-fast 纪律（suite-hard-rules §1）：环境变量缺失即崩，禁止默认值兜底。
dev/test 由仓根 .env.local / .env.test 注入（三件套 key 集合走 L0.5 一致性门），
prod 由 deploy env-file 注入。家族 PG 三库接线在首个 REQ 落位时定型。
"""

from __future__ import annotations

import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent  # src/


def _env(key: str) -> str:
    """读必需环境变量；缺失/空值即崩（suite-hard-rules §1，无兜底）。"""
    value = os.environ.get(key)
    if not value:
        raise RuntimeError(f"缺少必需环境变量 {key}（suite-hard-rules §1 禁止默认值兜底）")
    return value


SECRET_KEY = _env("DJANGO_SECRET_KEY")
DEBUG = _env("DJANGO_DEBUG") == "true"
ALLOWED_HOSTS = [h.strip() for h in _env("DJANGO_ALLOWED_HOSTS").split(",") if h.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "tenants",
    # DB-First 生成区（scripts/scaffold-models.py 产物，禁手改；schema 漂移由
    # tests/test_schema_parity.py 逐列对账拦截）
    "entities",
    "authn",
    "oauth",
    "me",
    "tenant_roles",
    "tenant_role_menus",
    "tenant_members",
    # 切片批 T6：admin 面（admin-clients 维护 + admin users-search）
    "admin_clients",
    "admin_users",
    # slice batch T7: tenant applications / client menus / public metadata
    "tenant_applications",
    "client_menus",
    "apps_public",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # 家族 CORS 契约（rails insert_before 0 同位：最外层，401 也带 Allow-Origin）
    "config.cors.FamilyCorsMiddleware",
]

ROOT_URLCONF = "config.urls"

# DB-First 生成区（家族裁定镜像 lab-django 同名段）：junction/复合键实体是
# managed=False 的 legacy 多 primary_key=True 形（只映射既有表，Meta.pk 取首列），
# models.E026 是预期形态不是错误——runserver/migrate 系统检查静音
# （pytest-django 本就不跑检查，T9 CT live 起服实拦）。查询路径全走 filter(全键)。
SILENCED_SYSTEM_CHECKS = ["models.E026"]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# 家族 PG 三库（dev/test=本机 127.0.0.1:54321）：DATABASE_URL 单串注入，
# 与家族各后端同形。django 只是消费方，库名归家族档案（docs/families/*.md）管。
DATABASES = {
    "default": dj_database_url.parse(_env("DATABASE_URL"), conn_max_age=0),
}

# JWT（HS256，家族镜像同一 JWT_SIGNING_KEY——nextjs src/lib/jwt.ts 注释的镜像约定）。
JWT_SIGNING_KEY = _env("JWT_SIGNING_KEY")
JWT_ISSUER = _env("JWT_ISSUER")
JWT_AUDIENCE = _env("JWT_AUDIENCE")
_jwt_ttl_raw = _env("JWT_TTL_SECONDS")
if not _jwt_ttl_raw.isdigit() or int(_jwt_ttl_raw) <= 0:
    raise RuntimeError("JWT_TTL_SECONDS 必须为正整数（suite-hard-rules §1 禁止默认值兜底）")
JWT_TTL_SECONDS = int(_jwt_ttl_raw)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "saas_identity_platform_django.auth.BearerAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    # authn 家族错误信封（ApiError→{code,message}；其余 DRF 原生异常默认处理）
    "EXCEPTION_HANDLER": "authn.errors.envelope_exception_handler",
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
