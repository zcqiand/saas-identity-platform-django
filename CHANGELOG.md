# CHANGELOG

格式参照 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

## [Unreleased]
- feat(infra): /health 家族探活 + FamilyCorsMiddleware + **prod 进 deploy 链**（2026-12-10
  切换器七栈同步批 saas-django 槽收口；人裁「全链进 deploy 链」）。
  - GET /health → `{"status":"ok","stack":"django","family":"saas"}`（rails
    HealthController 镜像；infra 面不进 manifest，route parity EXTRA_ROUTE_ALLOWLIST
    唯一放行；`src/infra/` 新包）。
  - FamilyCorsMiddleware（`src/config/cors.py`，rails rack-cors 镜像，40 行自写不引
    django-cors-headers；env SAAS_CORS_ALLOWED_ORIGINS fail-fast 无兜底；OPTIONS
    预检短路；MIDDLEWARE 最外层=401 也带 Allow-Origin）。红证 3F 在案
    （tests/test_infra_health_cors.py 四例 TDD red→green）。
  - deploy 五件套：Dockerfile（python:3.11-slim + gunicorn==23.0.0 显式装依赖 +
    PYTHONPATH=/app/src——src/ 三顶层包 setuptools src-layout 收不进，禁 `pip install .`）/
    ci.yml（test job=ephemeral PG saas_p2_test + shared 兄弟仓 migrate/seed 真库链 +
    L1-L4 + 镜像冒烟含 CORS 预检探针；deploy job=kotlin 同形 tag push）/
    deploy/saas-identity-platform-django.sh（django.env 八键自举 + upsert 密钥类 +
    origin 级 CORS 无损追加）/ deploy/nginx-vps.conf.example。端口 X17=5113
    （host=container），`https://saas-django.xiangru.uk`。
  - .gitignore 补 .env.production（真值 secret 不进 git，kotlin/springboot 先例）；
    .env.example/.env.test 补 SAAS_CORS_ALLOWED_ORIGINS（saas dev 5 origin，L0.5 三文件
    严格相等）。tag `v0.1.0-20261210` 首航。
  - 首航两修（tag run 48460335460 实付）：① psycopg2-binary 显式进主依赖与镜像
    （django-stubs 插件 import settings 必需，CI fresh 环境即炸，run 48453022714
    同族实锤）；② 冒烟探针 grep `'"status":"ok"'` → `'"status": *"ok"'`——django
    /health 回带空格 JSON（`{"status": "ok", ...}`），紧凑形状 grep 永不命中 =
    60s 超时假红（body 每秒取到、日志每秒打印，指纹在册）。

- fix(tenant): tenant status 读写两侧两态正典 **1=active / 0=suspended**（2026-12-05 人裁，
  全家族 tenant status 两态收敛批；弃 1/2 制）。`STATUS_TO_SMALLINT` suspended 2→0
  （写侧唯一路径=POST 建租户恒 active→1，行为不变）；`status_from_smallint` 读侧改
  1=active 其余 suspended（重浇前存量 2/3 老行读 suspended，两态语义下正确）；
  models.py tenant.status 注记两态正典化。新增两态往返断言（映射单测 + 构造行
  status=0 直建读回 suspended，不依赖重浇）。兄弟仓同步清单：nextjs / rails /
  laravel / springboot / fastapi / shared（同批各自两态收敛，见各仓 CHANGELOG）。

- chore(rename): 系统显示名统一（suite 全家族批）——「实验室管理系统」→「建筑工程实验室管理系统」；「身份平台」名称位（标题/品牌/包描述/UI 标签）→「SaaS 多租户多应用身份平台」，行文短称保留。同批兄弟仓同节奏提交。
