# CHANGELOG

格式参照 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

## [Unreleased]
- fix(tenant): tenant status 读写两侧两态正典 **1=active / 0=suspended**（2026-12-05 人裁，
  全家族 tenant status 两态收敛批；弃 1/2 制）。`STATUS_TO_SMALLINT` suspended 2→0
  （写侧唯一路径=POST 建租户恒 active→1，行为不变）；`status_from_smallint` 读侧改
  1=active 其余 suspended（重浇前存量 2/3 老行读 suspended，两态语义下正确）；
  models.py tenant.status 注记两态正典化。新增两态往返断言（映射单测 + 构造行
  status=0 直建读回 suspended，不依赖重浇）。兄弟仓同步清单：nextjs / rails /
  laravel / springboot / fastapi / shared（同批各自两态收敛，见各仓 CHANGELOG）。

- chore(rename): 系统显示名统一（suite 全家族批）——「实验室管理系统」→「建筑工程实验室管理系统」；「身份平台」名称位（标题/品牌/包描述/UI 标签）→「SaaS 多租户多应用身份平台」，行文短称保留。同批兄弟仓同节奏提交。
