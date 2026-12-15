"""authn 域 —— auth 2 op（M01.F04.I01 login / I06 logout），本地验密（家族正典）。

rails/laravel LoginService 全文镜像：查询 SysUser 本地校验（plain: 前缀直等 +
bcrypt 兜底）+ 本地 mint HS256 JWT + token 对落库。未知用户/错密码同 401 同 body；
无 active membership / tenant 停用 → 403；未知 clientId → 400。
"""
