# saas-identity-platform-django — prod 容器（X17 段 5113，host=container）
#
# 家族 deploy 链同款（fastapi/kotlin 先例）：
#   VPS nginx 终结 TLS → proxy_pass http://127.0.0.1:5113 → 容器 gunicorn。
#   CI deploy job build & push（latest + tag 双份）→ VPS deploy/deploy*.sh 拉镜像起容器。
#
# 端口是家族契约（docs/conventions/multi-repo-family.md §6 X17=5113），钉死在
# CMD 里不走 env 兜底（suite 硬规则 §1 同款口径：fail-fast，不留静默默认）。
#
# 不走 `pip install .`：本仓 src/ 下是 config/tenants/infra 三个顶层包（pytest
# pythonpath=["src"] 同款布局），setuptools src-layout 自动发现只收
# saas_identity_platform_django 单包——装了 gunicorn 也找不到 config.wsgi。
# 改为显式装 runtime 依赖 + PYTHONPATH=/app/src 直跑（依赖清单与 pyproject 逐条
# 对齐，漂移在镜像构建期暴露）；gunicorn 为 deploy 链唯一新增运行时依赖。
FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir \
    "Django>=5.0,<6" \
    "djangorestframework>=3.15" \
    "dj-database-url>=2.1" \
    "PyJWT==2.15.0" \
    "psycopg2-binary>=2.9" \
    "httpx>=0.28" \
    "pydantic>=2.12" \
    "email-validator>=2.2" \
    "gunicorn==23.0.0"

COPY src/ ./src/

ENV PYTHONPATH=/app/src

EXPOSE 5113
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:5113", "--workers", "2", "--timeout", "60"]
