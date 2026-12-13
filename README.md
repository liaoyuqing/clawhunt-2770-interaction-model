# crm_interaction：会员互动记录表模型与迁移

本仓库是工单 S2-CRM-004 的交付物：互动记录表的 SQLAlchemy 2 模型、Alembic 迁移、
数据库约束测试、以及 1 万条数据下的查询计划实测。所有演示数据都是脚本即时生成的虚构数据，
仓库内不含任何连接串、主机名、账号口令或真实个人信息。

## 1. 目录

```
crm/models/interaction.py            互动记录模型（字段、CHECK、索引、外键）
crm/models/base.py                  声明式基类与命名约定
crm/models/company.py               crm_company 最小桩（外键目标）
crm/models/contact.py               crm_contact 最小桩（外键目标）
crm/repositories/interaction_repo.py 企业时间线查询（取最近 20 条）
alembic/versions/0001_crm_company_contact_stub.py  基线：外键目标表
alembic/versions/0002_crm_interaction.py           互动记录表、约束与索引
tests/                              约束、目录结构、仓储查询、迁移往返测试
scripts/seed_demo.py                生成 1 万条虚构互动数据
scripts/explain_recent.py           打印并校验时间线查询的执行计划
scripts/schema_report.py            打印表、索引、约束与服务器版本
evidence/                           每条结论对应的真实命令输出
```

## 2. 依赖与运行环境

| 组件 | 版本 |
| --- | --- |
| Python | 3.11.9 |
| PostgreSQL | 16.16（含 pg_trgm 1.6） |
| SQLAlchemy | 2.0.36 |
| Alembic | 1.14.0 |
| psycopg | 3.2.3 |
| pytest | 8.3.4 |

安装：`pip install -r requirements.txt`。

连接串只从环境变量读取，仓库里没有任何默认值：

```
CRM_DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:<port>/<database>
CRM_DB_SCHEMA         # 可选：设置后 search_path 固定为 "<schema>,public"，测试用它隔离
```

## 3. 迁移

```
python -m alembic upgrade head      # 0001 -> 0002
python -m alembic current           # 0002 (head)
python -m alembic check             # No new upgrade operations detected.
python -m alembic downgrade base    # 退到空库，再 upgrade head 可重放
```

`alembic check` 把 ORM 元数据与数据库实际结构逐项比对（含类型、默认值、索引表达式），
输出 `No new upgrade operations detected.` 表示零漂移。原始输出见 `evidence/01_alembic_upgrade.log`、
`evidence/03_alembic_check.log`、`evidence/04_roundtrip.log`。

## 4. 表结构

`crm_interaction` 共 20 列：

| 列 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | uuid | 否 | 主键，默认 gen_random_uuid() |
| org_id | uuid | 否 | 租户，所有查询索引的前导列 |
| site_id | uuid | 是 | 站点 |
| company_id | uuid | 否 | 外键 -> crm_company(id)，ON DELETE RESTRICT |
| contact_id | uuid | 是 | 外键 -> crm_contact(id)，ON DELETE SET NULL |
| type | varchar(20) | 否 | visit/call/wechat/meeting/event/email/other |
| occurred_at | timestamptz | 否 | 发生时间 |
| duration_minutes | integer | 是 | 时长，0..1440 |
| summary | text | 否 | 纪要正文，1..5000 字符 |
| next_action | varchar(200) | 是 | 下一步动作 |
| next_action_due | date | 是 | 下一步时间 |
| lead_id | uuid | 是 | 线索表由后续工单创建，本迁移只建列不建外键 |
| opportunity_id | uuid | 是 | 商机表同上 |
| source | varchar(20) | 否 | manual/import/system，默认 manual |
| owner_user_id | uuid | 是 | 负责人 |
| merged_into_id | uuid | 是 | 自引用 -> crm_interaction(id)，ON DELETE SET NULL |
| created_at / updated_at | timestamptz | 否 | 默认 now() |
| created_by | uuid | 是 | 创建人 |
| deleted_at | timestamptz | 是 | 软删除 |

数据库级约束（不是应用层校验，直接 SQL 也绕不过）：

```
CHECK (duration_minutes BETWEEN 0 AND 1440)         -- ck_crm_interaction_duration_minutes
CHECK (char_length(summary) BETWEEN 1 AND 5000)    -- ck_crm_interaction_summary_length
CHECK (type IN (...))                              -- ck_crm_interaction_type
CHECK (source IN (...))                            -- ck_crm_interaction_source
```

索引：

```
CREATE INDEX ix_crm_interaction_org_company_occurred_at ON crm_interaction USING btree (org_id, company_id, occurred_at DESC)
CREATE INDEX ix_crm_interaction_org_contact_occurred_at ON crm_interaction USING btree (org_id, contact_id, occurred_at DESC)
CREATE INDEX ix_crm_interaction_org_owner_occurred_at   ON crm_interaction USING btree (org_id, owner_user_id, occurred_at DESC)
CREATE INDEX ix_crm_interaction_summary_trgm            ON crm_interaction USING gin (summary gin_trgm_ops)
```

列类型、默认值、索引表达式与约束定义的逐项实测输出见 `evidence/02_schema_report.log`。

## 5. 测试

测试在自己的 schema 里建表（默认 `p2770_pytest`，可改 `CRM_DB_SCHEMA`），结束后 DROP，不触碰其它 schema。

```
python -m pytest -v
```

覆盖：约束拒绝（duration_minutes=1441、-1、144000；summary 空串、5001、5005 字符）、
约束边界接受（0、1440、1、5000 字符）、NULL 与非空、枚举取值、source 默认值、三条外键、
`lead_id`/`opportunity_id` 允许任意 UUID、目录结构（列类型/默认值/索引/约束）、仓储查询（最近 20 条、软删排除、租户隔离）、
以及 upgrade -> downgrade base -> upgrade head 往返 + `alembic check`。

实测 30 个用例全部通过，原始输出 `evidence/05_pytest.log`。

## 6. 1 万条数据下的查询计划

演示库由 `scripts/seed_demo.py` 生成：1 个租户、40 家公司、120 个联系人、10000 条互动记录，
其中 2000 条集中在一家公司（真实业务里头部客户记录最多），插入后执行 `ANALYZE`。

```
python scripts/seed_demo.py --rows 10000
python scripts/explain_recent.py
```

`scripts/explain_recent.py` 用与 `crm/repositories/interaction_repo.py` 相同的语句做 EXPLAIN：
按 `org_id` + `company_id` 过滤、排除软删、按 `occurred_at DESC` 取前 20 条。

实测输出（原始内容见 `evidence/07_explain.log`）：

```
total interactions: 10000
rows for the explained company: 2000
index under test: ix_crm_interaction_org_company_occurred_at

Limit  (cost=0.29..6.83 rows=20 width=204) (actual time=0.023..0.029 rows=20 loops=1)
  Buffers: shared hit=3
  ->  Index Scan using ix_crm_interaction_org_company_occurred_at on crm_interaction  (cost=0.29..655.10 rows=2000 width=204) (actual time=0.022..0.027 rows=20 loops=1)
        Index Cond: ((org_id = ...::uuid) AND (company_id = ...::uuid))
        Filter: (deleted_at IS NULL)
        Buffers: shared hit=3
Planning Time: 0.185 ms
Execution Time: 0.051 ms

returned rows: 20
RESULT: OK - plan uses ix_crm_interaction_org_company_occurred_at
```

结论：计划为 `Index Scan`，索引名 `ix_crm_interaction_org_company_occurred_at`，
命中 `Index Cond` 的两列前缀，`occurred_at DESC` 由索引顺序直接满足，没有额外 Sort 节点；
只读 3 个 buffer、0.051 ms 返回 20 行。

## 7. 集成说明

* `0001` 建的是 `crm_company` / `crm_contact` 的最小桩，只为让本工单能独立验证外键。
  合并到主干时由这两个工单自己的迁移替换，`0002` 的外键定义不需要改。
* `lead_id`、`opportunity_id` 只建列：线索/商机表晚于本表，外键由那两个迁移补。
* `merged_into_id` 是合并去重后的指向，`ON DELETE SET NULL` 避免删主记录时连带失败。

## 8. 证据文件

| 文件 | 内容 |
| --- | --- |
| evidence/01_alembic_upgrade.log | 空库 upgrade head 的完整输出 |
| evidence/02_schema_report.log | 建表后的列数、索引、约束、服务器版本 |
| evidence/03_alembic_check.log | current 与 check（零漂移） |
| evidence/04_roundtrip.log | downgrade base、退库后只剩 alembic_version、再 upgrade、current、check |
| evidence/05_pytest.log | 30 个用例的逐条结果 |
| evidence/06_seed.log | 1 万条虚构数据的灌入结果与表大小 |
| evidence/07_explain.log | 时间线查询的执行计划与索引校验 |
| evidence/08_schema_after_seed.log | 灌数后的表/索引/约束与行数 |
| evidence/09_environment.log | Python 与各依赖库版本 |