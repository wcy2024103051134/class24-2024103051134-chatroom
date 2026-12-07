# 数据流向（六条路径）

每条路径按"触发动作 → 经过组件 → 读写哪个存储 → 失败分支"说明。

## 路径 1 登录

- 触发：用户在 `/login` 提交昵称。
- 组件：视图层校验长度（1~32）→ 服务层 `login()` → Redis `SADD chat:nick:pool`（单命令占位）→ MySQL `INSERT INTO account`。
- 写：Redis 占位在前，MySQL 落库在后；MySQL 的 `PRIMARY KEY(nick)` 是唯一性的最终裁决。
- 令牌：`secrets.token_urlsafe(24)` 生成，`SETEX chat:token:<token> 1800 <nick>`；Cookie 只存令牌本身，`HttpOnly + SameSite=Lax`，不存昵称。
- 失败分支：
  - `SADD` 返回 0（已被占用）→ 校验账号表确有该昵称 → 返回 409「昵称已被占用」，不落库。
  - `SADD` 成功但 MySQL 唯一约束冲突（另一进程抢先落库）→ `SREM` 回滚占位，返回 409，避免 Redis 脏占位。
  - MySQL 不可用 → 回滚占位，返回 503「持久层暂不可用」。不让"只在内存里的账号"通过。

## 路径 2 发送消息

- 触发：`POST /api/send`。
- 校验顺序：登录态（令牌 → 昵称）→ 非空 → 长度 ≤500 → 刷屏判定。
- 限流：`SET chat:rate:<nick>:<md5(内容)> 1 NX EX 120`。成功即首条；失败直接 `TTL` 取剩余秒数，返回 429「请 N 秒后再发」。判重与写入合成一条命令，不存在"先读后写"的竞态窗口。
- 写：`INCR chat:msgseq:<nick>` 取序号 → 构造消息体（`idem` 为 UUID4、`seq`、`content`、`ts`）→ 一条管道完成 `LPUSH chat:hot:messages`、`LTRIM 0 199`、`RPUSH chat:archive:queue`、`SADD chat:online:set`、`HSET chat:active:hash`。
- 何时返回成功：管道执行完即返回 200，**此刻数据只在 Redis**。
- 归档时机：后台 Worker 每 0.25 秒轮询队列，一次取 50 条 → `INSERT IGNORE` → `LTRIM`。允许丢失的时间窗为"消息写入 Redis 尚未落库且进程被 kill"的区间，实测 P95 0.39 秒，窗口上限即 Worker 轮询间隔（约 0.25~1 秒）。

## 路径 3 读热消息

- 结构：`LRANGE chat:hot:messages 0 19`，返回"新到旧"，模板反转后按时间正序渲染。
- 为空时回源：`SELECT ... FROM message ORDER BY id DESC LIMIT 200` → 逐条补齐 `ts/ts_dt` → `DEL + RPUSH` 覆盖热窗口 → 再取前 20 条。回填上限固定 200，绝不把全量历史灌回内存。
- 失败分支：Redis 不可用则整个聊天页不可用（热区是主路径）；MySQL 不可用时热窗口仍可读，页面顶部出现降级横幅。

## 路径 4 读历史消息

- 走 MySQL（`/history`），不经过 Redis。
- 分页：键集分页 `WHERE id < :cursor ORDER BY id DESC LIMIT 20`，游标是上一页最后一条的 `id`；`has_more = len(rows) == 20`，为 False 时页面显示"已经到最早的一页了"。
- 为什么不能走缓存：历史是**无界**数据，缓存只能覆盖最近 200 条；且历史查询是低频、可容忍几十毫秒的操作，用内存换这点延迟不划算。另外键集分页依赖有序主键，Redis List 无法按任意游标随机定位。

## 路径 5 在线用户与登出

- 在线状态：`SADD chat:online:set <nick>` + `HSET chat:active:hash <nick> <ts>`，每次带令牌的请求都会刷新（`touch_and_mark` 一次管道）。
- 超时判定：`HGETALL chat:active:hash`，`now - ts > 600` 判为离线，随后 `SREM` + `HDEL` 清理。50 人规模下全量扫描成本可忽略。
- 登出：`DEL chat:token:<token>`、`SREM chat:online:set`、`HDEL chat:active:hash`，并写审计表 `action='logout'`。昵称占位**不释放**——昵称是账号身份，释放会导致同名顶替。

## 路径 6 故障分支

| 故障 | 现象 | 降级与恢复 |
| --- | --- | --- |
| 停掉 MySQL | 新用户登录失败（503）；已登录用户仍可发消息，页面出现"持久层暂不可用"横幅；归档 Worker 反复失败并打 `chat:mysql:down` 标记（5 秒 TTL） | 消息留在热窗口与归档队列，MySQL 恢复后 Worker 自动追平；`chat:mysql:down` 被清除，横幅消失 |
| 清空 Redis（FLUSHDB） | 所有会话失效，需重新登录；热窗口为空但会自动回源；在线列表清空 | 运行 `python scripts/rebuild_redis.py`：从账号表重建昵称集合、从消息表重建最近 200 条与各昵称序号；再执行 `--check` 对账，差异为 0（实测见 `docs/test-report.md`） |
| 发送后进程被 kill | 该条消息可能尚未落库 | 丢失窗口 = Worker 轮询间隔；本次实测 P95 0.39 秒，最大 0.42 秒 |
| 归档中断 | 队列积压 | Worker 每轮最多 6 批 × 50 条排空；队列空时用 `reconcile()` 以热窗口补偿：把热窗口中 `seq > MAX(seq)` 的消息重新入库，靠唯一索引去重 |