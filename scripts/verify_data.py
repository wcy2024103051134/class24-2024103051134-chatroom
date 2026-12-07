"""两库现场核对脚本。

用途：答辩时当着老师的面运行，一次性打印 MySQL 与 Redis 的真实数据，
并做热窗口与持久层的对账，最后给出 PASS / FAIL 结论。

运行：双击桌面“一键核对两库数据”，或在本目录执行
      .venv\\Scripts\\python.exe scripts\\verify_data.py
"""

import io
import os
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

import pymysql  # noqa: E402
import redis  # noqa: E402

from config import MYSQL, REDIS, K_HOT, K_ONLINE, K_NICK_POOL, K_ACTIVE, K_QUEUE  # noqa: E402

LINE = "=" * 68


def mysql_conn():
    return pymysql.connect(
        host=MYSQL["host"], port=MYSQL["port"], user=MYSQL["user"],
        password=MYSQL["password"], database=MYSQL["database"],
        charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor,
    )


def main() -> int:
    print(LINE)
    print("MySQL 持久层")
    print(LINE)
    conn = mysql_conn()
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM account")
        accounts = cur.fetchone()["n"]
        cur.execute("SELECT COUNT(*) AS n FROM message")
        messages = cur.fetchone()["n"]
        cur.execute("SELECT COUNT(*) AS n FROM audit_log")
        audits = cur.fetchone()["n"]
        cur.execute("SELECT nick, created_at, last_login_at FROM account ORDER BY created_at")
        acc_rows = cur.fetchall()
        cur.execute("SELECT id, nick, seq, LEFT(content, 18) AS content, send_time "
                    "FROM message ORDER BY id DESC LIMIT 5")
        msg_rows = cur.fetchall()
        cur.execute("SELECT nick, action, ip, created_at FROM audit_log ORDER BY id DESC LIMIT 5")
        log_rows = cur.fetchall()

    print(f"账号 {accounts} 个 / 消息 {messages} 条 / 审计日志 {audits} 条")
    for r in acc_rows:
        print(f"  [账号] {r['nick']}  创建 {r['created_at']}  最近登录 {r['last_login_at']}")
    print("  最近 5 条消息（id 倒序）：")
    for r in msg_rows:
        print(f"    #{r['id']} {r['nick']} seq={r['seq']} {r['send_time']}  {r['content']}")
    print("  最近 5 条登录日志：")
    for r in log_rows:
        print(f"    {r['created_at']} {r['nick']} {r['action']} from {r['ip']}")
    conn.close()

    print()
    print(LINE)
    print("Redis 加速层")
    print(LINE)
    r = redis.Redis(host=REDIS["host"], port=REDIS["port"], db=REDIS["db"],
                    decode_responses=True, protocol=2)
    hot_len = r.llen(K_HOT)
    online = sorted(r.smembers(K_ONLINE))
    pool = sorted(r.smembers(K_NICK_POOL))
    queue_len = r.llen(K_QUEUE)
    active = r.hgetall(K_ACTIVE)

    print(f"dbsize = {r.dbsize()}")
    print(f"  热窗口 {K_HOT} 长度 = {hot_len}（上限 200）")
    print(f"  在线集合 {K_ONLINE} = {online}")
    print(f"  昵称集合 {K_NICK_POOL} = {pool}")
    print(f"  待归档队列 {K_QUEUE} 长度 = {queue_len}")
    print(f"  活跃时间 {K_ACTIVE} = {active if active else '{}'}")
    for key in sorted(k for k in r.keys("*") if k.startswith("chat:msgseq:")):
        print(f"  序号 {key} = {r.get(key)}")
    for key in sorted(k for k in r.keys("chat:token:*")):
        print(f"  令牌 {key} 归属 {r.get(key)} 剩余 {r.ttl(key)} 秒")

    print()
    print(LINE)
    print("对账")
    print(LINE)
    checks = [
        ("热窗口条数 ≤ 200", hot_len <= 200, f"当前 {hot_len}"),
        ("热窗口条数 ≤ MySQL 消息总数", hot_len <= messages, f"{hot_len} ≤ {messages}"),
        ("昵称集合 ⊆ MySQL 账号", set(pool) <= {x["nick"] for x in acc_rows}, f"{pool}"),
        ("待归档队列已清空", queue_len == 0, f"当前 {queue_len}"),
    ]
    ok = True
    for name, passed, detail in checks:
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}　{detail}")
        ok = ok and passed
    print()
    print("结论：" + ("两库状态一致，核对通过。" if ok else "存在不一致，请检查上面标 FAIL 的项。"))
    print(LINE)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())