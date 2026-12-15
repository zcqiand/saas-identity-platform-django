"""authn 域 —— auth 2 op（M01.F04.I01 login / I06 logout）+ AuthService seam。

恒真链（家族裁定，lab 五仓同款）：dev 密码登录内部代理 saas IdP（saas-nextjs）换真
token；saas 4xx → 401 不透传；5xx/不可达 → 502 SAAS_UNAVAILABLE。测试注 fake seam
（authn.state），禁真 HTTP。
"""
