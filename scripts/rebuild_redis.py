"""重建脚本：Redis 被清空后，从 MySQL 重建可重建的 key，并输出对账差异。

用法：
    python scripts/rebuild_redis.py            # 重建 + 对账
    python scripts/rebuild_redis.py --check    # 只对账，不重建

重建范围（仅"可重建"数据）：
    chat:nick:pool      <- account.nick 全量
    chat:hot:messages   <- message 最近 200 条（新到旧）
    chat:msgseq:<nick>  <- message 中该昵称的 MAX(seq)
不可重建（重建后必然丢失，属易失状态）：会话令牌、在线集合、活跃时间映射、限流标记。
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

import config as C          # noqa: E402
import mysql_store as M     # noqa: E402
import redis_store as R     # noqa: E402


def rebuild():
    nicks = M.all_nicks()
    c = R.client()
    c.delete(C.K_NICK_POOL)
    if nicks:
        c.sadd(C.K_NICK_POOL, *nicks)

    rows = M.latest_messages(C.HEAT_WINDOW)
    for r in rows:
        r["ts"] = r["send_time"].timestamp()
        r["ts_dt"] = r["send_time"].strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        r.pop("send_time", None)      # datetime 不可 JSON 序列化
    R.replace_hot(rows)

    c.delete(C.K_ONLINE, C.K_ACTIVE)      # 易失状态，只清理不重建
    for nick, mx in M.max_seq_map().items():
        R.reset_seq(nick, mx)
    return len(nicks), len(rows)


def check():
    """对账：昵称集合差异 + 热窗口逐条差异。"""
    db_nicks = set(M.all_nicks())
    rd_nicks = set(R.client().smembers(C.K_NICK_POOL))
    nick_diff = sorted(db_nicks ^ rd_nicks)

    db_rows = M.latest_messages(C.HEAT_WINDOW)
    rd_rows = R.hot_messages(C.HEAT_WINDOW)
    db_ids = [r["idem"] for r in db_rows]
    rd_ids = [m["idem"] for m in rd_rows]
    msg_diff = [x for x in set(db_ids) ^ set(rd_ids)]
    order_ok = db_ids == rd_ids

    print("=" * 62)
    print("对账结果")
    print("=" * 62)
    print(f"账号表条数        : {len(db_nicks)}")
    print(f"Redis 昵称集合    : {len(rd_nicks)}")
    print(f"昵称集合差异条数  : {len(nick_diff)}  {nick_diff[:5] if nick_diff else ''}")
    print(f"MySQL 最近窗口    : {len(db_rows)} 条")
    print(f"Redis 热窗口      : {len(rd_rows)} 条")
    print(f"热窗口差异条数    : {len(msg_diff)}  {msg_diff[:5] if msg_diff else ''}")
    print(f"顺序一致          : {order_ok}")
    total = len(nick_diff) + len(msg_diff) + (0 if order_ok else 1)
    print(f"差异合计          : {total}")
    print("=" * 62)
    return total


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只对账不重建")
    args = ap.parse_args()
    if not args.check:
        n_nick, n_msg = rebuild()
        print(f"[rebuild] 已从 MySQL 重建：昵称 {n_nick} 个，热消息 {n_msg} 条")
    sys.exit(0 if check() == 0 else 1)