# 测试报告（实测数据）

- 测试时间：2026-12-07
- 环境：Windows 11 / Python 3.13.18 / Flask 2.3.3 / PyMySQL 2.2.8 / redis-py 8.2.0 /
  MySQL 8.0.44 / Redis 5.0.14.1 / waitress（WSGI）/ 本机回环
- 服务入口：`python run_server.py`（waitress，8 线程）
- 每轮测试前执行 `reset_all()`：`TRUNCATE` 三张表 + `FLUSHDB`

## 1. 功能需求

| 编号 | 用例 | 实测 | 结论 |
| --- | --- | --- | --- |
| F1 | 5 轮 × 10 线程并发登录同一昵称 | 每轮 302 成功 1 次、409 拒绝 9 次，账号表每昵称 1 行 | PASS |
| F2 | 删除令牌后访问 `/chat` | 302 跳回 `/login` | PASS |
| F3 | 造 30 条后检查首屏 | 渲染 20 条 | PASS |
| F4 | 501 字 / 重复内容 | 400「单条消息不超过 500 字」；429「请 120 秒后再发」，TTL=120 | PASS |
| F5 | 在线人数与登出、超时 | 基线 1 → 两人进入 3 → B 登出 2 → 幽灵用户（伪造 11 分钟无活动）被清理仍为 2 | PASS |
| F6 | 历史翻页 | 3 页 60 条无重复；翻完 331 条无重不漏；最早页提示出现 | PASS |
| F7 | 发 300 条后容量 | 热窗口 200 条，序号范围 #101~#300，MySQL 301 条全量可查 | PASS |

## 2. 非功能需求

| 编号 | 用例 | 实测 | 结论 |
| --- | --- | --- | --- |
| N1 | 并发下昵称唯一 | 同 F1，10 线程仅 1 次成功 | PASS |
| N2 | 发送接口 P95 | 基线（库内 200 条）：平均 2.65ms，P95 2.97ms，最大 27.93ms；累计 1251 条后：平均 2.81ms，P95 3.33ms，最大 27.46ms；P95 差值 +0.37ms | PASS |
| N3 | 落地时延 | 10 次抽样 205~387ms，平均 331ms，P95 387ms | PASS |
| N4 | 清空 Redis 后重建 | 昵称集合差异 0、热窗口差异 0、顺序一致 True、差异合计 0 | PASS |

## 3. 故障分支

| 用例 | 做法 | 实测 |
| --- | --- | --- |
| MySQL 不可用 | 用错误端口 3307 另起实例，真实走降级分支 | 登录 503 且页面提示；已登录用户发消息 200，消息留在热窗口与队列；聊天页出现降级横幅 |
| Redis 清空 | `FLUSHDB` 后执行重建脚本 | 昵称集合 0 → 重建 2 个；热窗口 0 → 重建 200 条；对账差异 0 |

## 4. 测试中暴露并修复的问题

| 现象 | 定位 | 处理 |
| --- | --- | --- |
| `/api/health` 500，`NameError: K_DOWN` | `redis_store` 漏导入 `K_DOWN` | 补导入；顺带把 RESP 协议显式设为 2（服务端为 Redis 5.0，不支持 HELLO/RESP3） |
| 回源回填报 `datetime not JSON serializable` | 回源行里带 `send_time` 的 `datetime` 对象 | 回填前统一转成 `ts` / `ts_dt` 字符串并 `pop('send_time')` |
| 发送接口 P95 一度 140ms | Werkzeug 开发服务器本身在本机每次请求耗 8~20ms 且抖动大（静态文件也一样） | 正式运行改用 waitress；同代码同库，P95 从 140ms 降到 3.03ms，说明此前测到的是服务器开销而非业务开销 |
| 落地时延首次抽样 3.2s | Worker 每秒 1 轮 × 50 条，积压时追不上（吞吐上限 50 条/秒） | Worker 改为每轮最多排空 6 批、轮询 0.25 秒；时延降到 P95 0.39 秒 |
| F6 断言偶发失败 | 异步归档在统计期间仍在写入，总数变化 | 测试中先 `wait_drain()` 等队列排空再统计，避免把异步落库当成翻页错误 |

## 5. 复现方式

```bash
python run_server.py            # 另开窗口
python tests/test_concurrency.py 5
python tests/test_functional.py
python tests/test_perf.py
python tests/test_recover.py
python tests/test_degrade.py
```

各脚本输出已存档为 `_out_*.txt`，并渲染成 `shots/11~15` 的图片。