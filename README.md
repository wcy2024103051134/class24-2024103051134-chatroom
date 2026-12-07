# 内部聊天室 —— MySQL 8.0 + Redis 5.0 双库协作实践

《酒店卡口基于 NoSQL 数据库检索技术项目实践》项目一：**用 Redis 开发一个聊天室网站**。

- 班级：24 卓越大数据工程师本科 1 班
- 学号：2024103051134
- 姓名：翁城曜
- 仓库命名：`24卓越大数据工程师本科1班-2024103051134-翁城曜-chatroom`

---

## 1. 项目简介

50 人以内的小型内部聊天室。用户输入昵称即可进入，页面显示最近消息与在线人数；
同一昵称 120 秒内不能重复发送相同内容；内存中的消息量恒定可控（热窗口 200 条）；
更早的消息仍可翻查；Redis 被清空后能由脚本从 MySQL 重建；MySQL 不可用时聊天不被阻断。

功能清单：昵称登录与会话保持、发送与刷屏限流、最近 20 条首屏、每页 20 条历史翻页、
在线人数与昵称列表、10 分钟无活动自动离线、崩溃/清空后的重建与对账。

## 2. 采用的架构类型

**分层单体（Layered Monolith）+ 旁路缓存（Cache-Aside）+ 热冷分层存储（Hot-Cold Tiering）**

```
浏览器 (Jinja2 页面 / fetch 轮询)
        │  只走 HTTP，不接触任何存储客户端
        ▼
Flask 视图层  app.py
        │
        ▼
服务层  services.py ──┬── 实时服务：redis_store.py ──► Redis 5.0（热区：会话/热窗口/在线/限流）
                      └── 持久服务：mysql_store.py ──► MySQL 8.0（冷区：账号/消息/审计）
                                    ▲
                        ArchiveWorker（批量、幂等、后台异步）
```

- Redis 是可从 MySQL 重建的**加速层与状态层**，MySQL 是**不可替代的持久层**。
- 读走旁路缓存（先 Redis，未命中回源 MySQL 且只回填最近 200 条）。
- 写走写后异步落库（请求只写 Redis，Worker 批量 INSERT IGNORE 落 MySQL）。

## 3. 数据架构要点

| 项 | 说明 |
| --- | --- |
| 可重建 | `chat:nick:pool`（账号表）、`chat:hot:messages`（最近 200 条）、`chat:msgseq:*`（MAX(seq)） |
| 可丢弃 | `chat:online:set`、`chat:active:hash`、`chat:rate:*`（易失状态与限流窗口） |
| 必须重新登录 | 会话令牌在 Redis 中，清空后无法恢复 |
| 幂等 | `message.idem_key` 唯一索引 + Redis 消息体同一 UUID，重复归档被 `INSERT IGNORE` 丢弃 |
| 关联 | 两库用昵称逻辑关联，不建外键、不做跨库 JOIN；消息表冗余昵称 |
| 分页 | `WHERE id < cursor ORDER BY id DESC LIMIT 20` 键集分页，翻页不重不漏 |

完整的数据流向、表结构与 key 清单见 `docs/architecture.md` 与 `docs/data-flow.md`。

## 4. 运行步骤

```bash
# 1) 建库建表（可直接执行）
mysql -u root -p < sql/schema.sql

# 2) 虚拟环境与依赖
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements.txt

# 3) 配置（复制后填自己的口令，不要提交 .env）
copy .env.example .env

# 4) 启动
python run_server.py              # http://127.0.0.1:5000
# 开发调试也可用：python src/app.py

# 5) 自测（服务需先启动）
python tests/test_concurrency.py 5
python tests/test_functional.py
python tests/test_perf.py
python tests/test_recover.py
python tests/test_degrade.py
```

环境实测版本：Python 3.13.18、Flask 2.3.3、PyMySQL 2.2.8、redis-py 8.2.0、
MySQL 8.0.44（InnoDB）、Redis 5.0.14.1（Windows 构建）。

## 5. 目录结构

```
├─ README.md
├─ requirements.txt
├─ .env.example / .gitignore
├─ run_server.py            # waitress 启动入口
├─ src/
│  ├─ app.py                # 视图层：路由、Cookie、渲染
│  ├─ services.py           # 服务层：登录、发送、读取、在线、归档 Worker
│  ├─ redis_store.py        # 实时服务：Redis 命令封装
│  ├─ mysql_store.py        # 持久服务：MySQL 语句封装
│  ├─ config.py             # 参数与 key 前缀
│  ├─ templates/            # login / chat / history / base
│  └─ static/style.css
├─ sql/schema.sql           # 建库建表脚本
├─ scripts/rebuild_redis.py # 重建 + 对账
├─ tests/                   # 并发、功能、性能、恢复、降级
├─ docs/                    # 架构、数据流向、key 登记、测试报告、提交计划
└─ shots/                   # 运行截图与截图生成脚本
```

## 6. Trae 使用说明

1. 用 Trae 打开本目录，内置终端执行 `python -m venv .venv` 与 `pip install -r requirements.txt`。
2. 编码、运行、调试全部在 Trae 内完成；报错先贴给 Trae 的 AI 对话分析，再自行修改（保存对话截图）。
3. 源代码管理面板逐次暂存提交，提交信息使用 `feat: / fix: / docs: / refactor:` 前缀，
   不少于 6 次有效提交（模板见 `docs/git-commit-plan.md`）。
4. 推送使用 GitHub 个人访问令牌（PAT），令牌不得写入仓库，也不得出现在截图里。

## 7. 验收对照表

| 编号 | 需求 | 结果 | 证据 |
| --- | --- | --- | --- |
| F1 | 昵称登录，1~32 位，重复拒绝 | 通过 | 并发 5 轮×10 线程，每轮仅 1 次成功，账号表每昵称 1 行 |
| F2 | 30 分钟无操作需重新登录 | 通过 | 删除令牌后访问 `/chat` 跳回登录页 |
| F3 | 首屏显示最近 20 条 | 通过 | 造 30 条后页面渲染 20 条 |
| F4 | ≤500 字；120 秒重复内容拒绝 | 通过 | 501 字 400；重复发送 429 且提示剩余秒数 |
| F5 | 在线人数与昵称，登出消失，10 分钟离线 | 通过 | 双窗口验证 + 伪造 11 分钟无活动被清理 |
| F6 | 每页 20 条，到最早页有提示 | 通过 | 翻 3 页 60 条无重复，全量 331 条覆盖，提示出现 |
| F7 | 热窗口 ≤200，更早只能查 MySQL | 通过 | 发 300 条后窗口 200 条，序号范围 #101~#300 |
| N1 | 并发下昵称唯一、限流准确 | 通过 | 10 线程并发仅 1 次成功 |
| N2 | 发送 P95 ≤100ms 且不随历史增长 | 通过 | 基线 P95 2.97ms，累计 1251 条后 P95 3.33ms |
| N3 | 落地时延 ≤3s | 通过 | 10 次抽样最大 387ms |
| N4 | 清空 Redis 可重建，差异为 0 | 通过 | FLUSHDB 后重建，对账差异合计 0 |
| D1 | 仓库含 README/.gitignore/≥6 次提交 | 待执行 | 本机未安装 Git，提交计划见 `docs/git-commit-plan.md` |
| D2 | 建库建表脚本可直接执行 | 通过 | `sql/schema.sql` 已实机执行 |
| D3 | 架构与数据架构说明 | 通过 | `docs/` 三份文档 |
| D4 | Trae 过程证据 | 待补充 | `shots/` 内已备页面与运行截图，Trae 内截图需本人补拍 |

## 8. 实训报告与截图

- 报告：`24卓越大数据工程师本科1班-2024103051134-翁城曜-整周实训报告.docx`（同名 `.pdf` 供预览），
  20 页，按指导书固定六部分组织，内嵌架构图、时序图与 15 张运行截图，附录含关键代码与运行步骤。
- 报告由本目录的 `make_report.py` 生成（python-docx），改数据后重跑即可再次出稿。
- `shots/09~15` 是把本机 `redis-cli` / `mysql` / 测试脚本的真实标准输出按终端样式重新排版后截取的图片，
  数据本身不是手写伪造；若老师要求“原生窗口截图”，可在 Trae 内置终端里按 `_out_*.txt` 的内容自行补拍。
- 截图生成脚本：`shots/make_shots.py`（页面）、`make_console_shots.py`（命令回显）、`make_diagram.py`（架构图与时序图）。