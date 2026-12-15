# CHANGELOG

格式参照 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

## [Unreleased]
- ci(contract-baseline): deploy 双闸之二接线（2026-12-16 身份面切片批 Task 10，
  REQ-2026-046）——ci.yml 新增 contract-baseline job（saas-identity-platform-laravel
  adc9bdc 正典换参：self=django :5113 `manage.py runserver --noreload` + 环境键照
  正典全集 DATABASE_URL/JWT 四件/CONTRACT_CLEANUP_PG_URL/SAAS_CORS_ALLOWED_ORIGINS/
  TRACE_MAP，另注 settings fail-fast 三键 DJANGO_SECRET_KEY/DJANGO_DEBUG/
  DJANGO_ALLOWED_HOSTS——CI 起服不走 conftest env_bootstrap 夹具，缺键 settings
  装载即 throw）+ sibling clone shared/nextjs/contract-test + shared migrate/seed
  真化基座 + 真 nextjs :5101 oracle 双起服 + CT 全量 `CONTRACT_TARGETS=nextjs,django`；
  deploy.needs 改 `[test, contract-baseline]` 双闸（deploy 仍仅 tag push 触发）。
- fix(infra): runserver/migrate 系统检查静音 models.E026（2026-12-16 身份面切片批
  Task 9，REQ-2026-028）——T1 DB-First 生成区 junction 实体（SysRoleMenu/
  TenantMemberRole）复合 PK 双 `primary_key=True` bare 形触发 E026，`manage.py
  runserver/migrate` 起服被系统检查拦（pytest-django `call_command` 建库不跑系统
  检查——检查面结构性盲区，192 测全绿仍漏）。
  `SILENCED_SYSTEM_CHECKS=["models.E026"]` + 新测 `test_system_checks_pass`
  （红→绿，193 全绿）；lab-django settings 同名段一字不差镜像（家族既定裁定非新
  裁量）。CT 双靶 live 收官 `CONTRACT_TARGETS=nextjs,django` 214/214 0 failed
  （runserver 须 env 全集：CI 契约比对 job 起服需显式灌 fail-fast 键，含
  SAAS_CORS_ALLOWED_ORIGINS——settings/FamilyCorsMiddleware 装载即 throw）。
- feat(tenants): admin-tenants 写面收链 2 op（2026-12-16 身份面切片批 Task 8，
  REQ-2026-028）——PATCH/DELETE /api/v1/admin/tenants/{id}（M00.F01.I04/I05，
  nextjs oracle [id]/route.ts 全镜像：name min2/max128、tenantKey min2/max64、
  status 两态正典枚举、无 body/非 dict/校验败 400、空补丁 zod-strip 原样返回
  updatedAt 不动、tenantKey 撞唯一键 409 CONFLICT 同 create 族信封、DELETE 预查
  404/命中 204 DB FK 级联清成员与订阅）+ route parity SLICE 补齐 47 op 全量
  （T6 admin 7 op + 本批 2 op，禁手写路径全 manifest 核对）+ authn/oauth 遗留
  Any 全清偿（SysUser/OauthCode/Principal 真类型 TYPE_CHECKING + dict[str, object]
  + cast 收窄，errors.py DRF handler context Any 带理由留守）。
  - 镜像登记 M00.F01.I04/I05 经 tree_change --report→--apply（免批 mirror，
    REQ-2026-028 锚），token 一写一焚 --status 归零自查过。
  - 14 新单测（patch 10 + delete 4）TDD red→green（405 → 全绿），仓内 pytest
    192 全绿，mypy --strict 77 文件 0 错误，L0-L5 全绿。
- feat(domains): tenants 子域其二 + clients/apps 面 12 op（2026-12-16 身份面切片批 Task 7，
  REQ-2026-028）——tenant_applications 4 op（M00.F05.I01-I04，CT 黑盒仲裁：订阅重复
  **400** 非 nextjs 409（CT 按 target 名分叉，django 落 400 rails 正典）+ expireTime
  ISO 带 Z 解析非 ISO 400 + 出参 expireTime null 键省略）+ client_menus 7 op
  （M04.F04.I01-I07，type directory/menu/button→smallint 1/2/3 无效缺省 button、
  status 写面数字/别名读面 detail 数字 vs parent/reorder 字符串别名（oracle
  statusFromSmallint 形状分叉）、parentId 零 UUID 哨兵=顶层、reorder orderedMenuIds
  逐位写 sort_order、空 patch=未知键剥离原样返回 only-读侧）+ apps_public 1 op
  （M04.F01.I06 匿名可读面 AllowAny 无 authentication_classes，恰三键
  clientId/clientName/status，status≠1 → 404）——nextjs oracle（REQ-2026-046）
  全镜像 + CT 三文件黑盒优先。
  - 整合裁定落地：`src/infra/pagination.py` page_params 单源（T5/T6 review 遗留
    4 处逐字 _page_params 拷贝收编改线，零响应形状变化）。
  - route parity SLICE 补 12 op + `<uuid:menu_id>`→`{menuId}` 归一化；镜像登记
    12 ID 经 tree_change --report→--apply（免批 mirror，REQ-2026-028 锚），token
    一写一焚 --status 归零自查过。
  - 38 新单测（applications 14 + menus 20 + apps-public 4）TDD red→green，仓内
    pytest 175 全绿，mypy --strict 0 错误，L0-L5 全绿，suite gate exit 0。
- feat(admin): admin 面 7 op（2026-12-16 身份面切片批 Task 6，REQ-2026-028）——
  admin_clients 6 op（M04.F01.I01-I05 list/create/detail/patch/delete + M04.F02.I01
  setStatus，nextjs oracle 全镜像：寻址=client_id 业务字符串列非 UUID、status 出参
  形状分叉正典 detail/patch 字符串 vs list/create/setStatus 数字、create 应用层默认
  3600/86400 + 密钥不回明文 + clientId DB 层唯一 409 CONFLICT、空 patch 原样返回
  only-updatedAt 短路）+ admin_users 1 op（M01.F05.I01 全平台 sys_user username/email
  icontains 模糊搜索，status SysUser 四值映射 2=invited/0=disabled/其余 active，
  不回 password）——错误信封族新增 ConflictError(409)；route parity SLICE 不扩
  （Task 8 收口），api_manifest.json 自 shared openapi 重生成（补 AdminUsers_listSysUsers
  等漂移）；镜像登记 M04/M01.F05 7 ID 经 tree_change 三轮 --report→--apply（免批
  mirror，REQ-2026-028 锚），token 各一写一焚 --status 归零自查过；24 新单测
  （clients 18 + users 6），L0-L5 全绿，suite gate exit 0。
- feat(tenants): tenants 子域其一 15 op（2026-12-16 身份面切片批 Task 5，REQ-2026-028）——
  tenant_roles 5 op（M00.F03.I01-I05，分页 0 基切片 + created_at asc,id asc 排序 +
  delete junction 手写级联 404-on-missing rails 正典）+ tenant_role_menus 3 op
  （M00.F04.I02-I04，rails replace_grants 差量事务 + 未知 menuId 400 MENU_NOT_FOUND
  2026-12-08 人裁②镜像）+ tenant_members 7 op（M00.F02.I01-I05/I08 + M01.F02.I01，
  relink 复用 2026-11-05 人裁 + status rails 双写 member+sys_user + 外租户角色静默
  忽略 rails 正典 + PATCH 只 email/mobile 5.13-①）——nextjs oracle（REQ-2026-046）
  全镜像 + rails/nextjs 正典分流。公共 seam：authn/guard.py verify_path_tenant
  （rails TenantGuard 镜像，mismatch → 403 FORBIDDEN）。route parity SLICE 11→26 op；
  镜像登记 15 ID 经 tree_change 两轮 --report→--apply（免批 mirror，REQ-2026-028
  锚），token 各一写一焚 --status 归零自查过；43 新单测（roles 19 + members 24），
  L0-L5 全绿，suite gate exit 0。
- feat(me): me 域 4 op（2026-12-16 身份面切片批 Task 4，REQ-2026-026/028）——GET /api/v1/me
  （M01.F01.I01 CurrentUser：roleIds 真值链 tenant_member_role ⨝ sys_role 四方对齐
  不按 tenant 过滤，email null 键省略禁空串兜底）+ GET /api/v1/me/tenants
  （M01.F03.I01 active TenantMembership 数组）+ POST /api/v1/me/tenants/{t}/switch
  （M01.F03.I02 无状态签发不写库，非成员/不存在 404 同面）+ GET /api/v1/me/menus
  （M04.F04.I08 授权集 ∪ 祖先闭包建树，按 active app 分组，节点字段 title 非 name，
  根 parent 全零哨兵归一 null）——nextjs oracle（REQ-2026-046）全镜像。
  - route parity SLICE 补 4 op（switch path 参数换名 me_tenant_id 避让 {id} 替换
    规则）；镜像登记 4 ID 经 tree_change --report→--apply（免批 mirror，REQ-2026-028
    锚）两轮完成（M01 段 + M04.F04 段），token 各一写一焚 --status 归零自查过；
  - tests/test_me_domain.py 16 例 TDD（red 404 路由缺失→green），仓内 pytest 67
    全绿，mypy --strict 0 错误。
- feat(oauth): oauth 域 2 op（2026-12-16 身份面切片批 Task 3，REQ-2026-028）——
  POST /api/v1/oauth/authorize（M04.F03.I01）+ POST /api/v1/oauth/token（M04.F03.I02），
  rails app/services/oauth 全镜像（家族正典）：
  authorize = Bearer 主体（tenant_id 取 Principal claim，body tenantId 忽略）+
  responseType 必须 "code" + scope 必填非空（2026-12-08 人裁③，缺/空 400 家族正典
  非 fastapi 422）+ client 存在性 + redirect 白名单（精确相等或前缀+'?'，DB 逗号
  串）→ code "ac_<uuid>" 5 分钟落 oauth_code，响应 {code, state}；
  token = 匿名面 AllowAny 双 grant：authorization_code 一次性消费（code 绑
  clientId、redirectUri 逐字比对、过期整行废弃、claim 原子性按 code 谓词删行校验
  影响行数）、refresh_token 同事务 rotate（旧行标 revoked、scope 继承 access 行、
  tenant 继承）；错误恒 400 {code: INVALID_CLIENT/INVALID_GRANT/INVALID_REQUEST/
  UNSUPPORTED_GRANT_TYPE}（rails TokenError 镜像）；token 对落库 persist_token_pair
  形状（access 行 "n/a" 1h + refresh rt_<uuid> 30d，两行带 tenant_id）；access JWT
  本地 mint HS256（T2 claims 同构）。
  - route parity SLICE 补 2 op；镜像登记 M04.F03.I01/I02 经 tree_change --report→
    --apply（免批 mirror，REQ-2026-028 锚），token 一写一焚 --status 归零自查过；
  - tests/test_oauth_domain.py 20 例 TDD（red 404 路由缺失→green），仓内 pytest
    51 全绿，gate L0-L5 exit 0（软告警 4 条：开发中无需求文档引用，非阻断）。
- refactor(authn): 代理形返工本地验密形（2026-12-16 Controller 架构裁决 supersedes
  同批 round 1；saasp 家族即 IdP 本体，代理形使自目标登录=nextjs 执行、契约双闸
  对 auth 域空转，且 prod 登录硬依赖 nextjs 可用性——六栈正典全本地验密）。
  - AuthService.login 本地验密（rails LoginService 全镜像）：`plain:{password}`
    前缀直等 + 非 `plain:` 走 bcrypt 兜底（`$2a$/$2b$/$2y$` 前缀校验，
    InvalidHash→False，laravel SysUser::passwordMatches 同款）；未知用户与错密
    同 401 body（禁用户枚举分叉）；tenantId=首条 active membership（tenant 须
    active，否则 403）；availableTenants=active memberships，clientId 有订阅集
    （TenantApplication 非空）才过滤（rails 正典；nextjs inner join 恒过滤，分叉
    在案）；未知 clientId→400（rails ArgumentError 镜像）。
  - JWT 本地 mint：HS256，claims {sub, tenant_id, iat, exp, iss, aud}（laravel
    JwtService.encode merge 形状 / nextjs signToken 同构），TTL=JWT_TTL_SECONDS；
    token 对落库镜像 rails persist_token_pair（access 行 token_id=at_<uuid>/
    access_token="n/a"/1h，refresh 行 rt_<uuid>/30d，两行都带 tenant_id 供
    refresh rotate 继承）。
  - 退役出站代理面：saas_client.py / state.py / SaasIdpUnavailableError(502) /
    SaasRejectedError / SAAS_BASE_URL（settings + .env.example/.env.test/
    .env.local/.env.production + deploy 脚本自举与补键两处 + ci.yml test/smoke
    两处）；httpx/pydantic 依赖退役（email-validator 留守）；errors 增
    AccessDeniedError(403 FORBIDDEN)。JWT×4 fail-fast 不变。
  - 测试返工 TDD red→green（10 例）：502/出站映射 seam 测试删除，换本地负路径
    （错密=未知用户同形 401 / membership 非 active 403 / 未知 clientId 400 /
    缺字段 400 保留）；password_matches 家族语义直测；JWT claims pyjwt.decode
    验签 + token 对落库断言；availableTenants 按种子断两行（alice 双 active
    membership，TenantApplication 无种子→不过滤）。CT tests/auth.test.ts 仍黑盒
    仲裁。gate L0-L5 全绿。
- feat(authn): auth 域 2 op + AuthService seam（2026-12-15 身份面切片批 Task 2，
  **已被上条返工取代，架构史留档**）。
  - `src/authn/` 新包：views（POST /api/v1/auth/login M01.F04.I01 / POST
    /api/v1/auth/logout M01.F04.I06，公开面 AllowAny）+ service（错误映射：saas
    4xx→401 INVALID_CREDENTIALS 不透传；5xx/不可达→502 SAAS_UNAVAILABLE）+
    saas_client（SaasIdpClient Protocol seam + HttpSaasIdpClient httpx 10s 超时出站）+
    state（测试注 fake 缝）+ errors（ApiError 族 + DRF EXCEPTION_HANDLER
    {code,message} 信封）+ serializers（契约三键 LoginRequest）。
  - 登录成功 = 契约 LoginResponse JSON 直出（nextjs 正典形状，CT tests/auth.test.ts
    黑盒仲裁）；登出恒 204（token 缺失/无效也 204）。
  - env 扩键：JWT_TTL_SECONDS（正整数 fail-fast）+ SAAS_BASE_URL（恒真链出站面）；
    .env.test/.env.example/.env.local/deploy 脚本自举与补键/ci.yml test+smoke env
    同批五面（L0.5 三文件严格相等门过）。
  - 依赖三面同批（django 首航指纹：pyproject + Dockerfile + ci.yml）：httpx /
    pydantic / email-validator（契约 DTO EmailStr 消费面）。
  - 镜像登记：M01.F04.I01/I06 经 tree_change.py --apply 免批类入仓 function-tree
    mirror（消费子集，规则六），L5 引用完整性收绿。
  - 测试 9 例 TDD red→green（tests/test_auth_login.py，fake seam 禁真 HTTP；出站面
    monkeypatch httpx.request）。gate L0-L5 全绿。
- feat(entities): entity DB-First 链落地——全家族 12 表模型生成区（2026-12-15 身份面
  切片批 Task 1）。
  - `scripts/scaffold-models.py`：information_schema 反推生成器（lab-django 同构第七
    链；uuid/varchar(max_length)/int2 全族映射，db_default 走 PG 侧默认，复合 PK
    双列 primary_key=True，--check 幂等复跑）。真源=shared drizzle 迁移链，本仓禁
    migrate/seed。
  - `src/entities/` 生成区 app：12 表模型（sys_user/sys_menu/sys_role/sys_role_menu/
    oauth_client/oauth_access_token/oauth_refresh_token/oauth_code/tenant/
    tenant_member/tenant_application/tenant_member_role），INSTALLED_APPS 注册，
    ruff 豁免（lab-django 生成区同款）。
  - `tests/test_schema_parity.py`：模型↔information_schema 逐列对账防线（列集/
    类型/可空/默认值/pk 四对账 + 家族语义锚点抽查）。
  - 手写面 `tenants/models.py` 原样保留（Tenant/TenantMember/TenantApplication/
    OAuthClient 继续工作，与生成区同表双注册合法）。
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
