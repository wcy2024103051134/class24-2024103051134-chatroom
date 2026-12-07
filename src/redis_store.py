"""Redis 连接与命令封装：实时服务层只允许调用这里的函数。"""
import json

import redis

from config import (
    REDIS, K_NICK_POOL, K_TOKEN, K_HOT, K_ONLINE, K_ACTIVE, K_RATE,
    K_SEQ, K_QUEUE, K_DOWN, SESSION_TTL, HEAT_WINDOW,
)

_pool = redis.ConnectionPool(**REDIS)


def client() -> redis.Redis:
    return redis.Redis(connection_pool=_pool)


# ---------------- 昵称占位（A2：单条命令完成判断+写入） ----------------
def occupy_nick(nick: str) -> bool:
    """SADD 的返回值即"是否首次占位"，原子，不做先查后写。"""
    return client().sadd(K_NICK_POOL, nick) == 1


def release_nick(nick: str) -> None:
    client().srem(K_NICK_POOL, nick)


def nick_exists(nick: str) -> bool:
    return bool(client().sismember(K_NICK_POOL, nick))


# ---------------- 会话令牌 ----------------
def issue_token(token: str, nick: str) -> None:
    client().setex(K_TOKEN + token, SESSION_TTL, nick)


def read_token(token: str):
    return client().get(K_TOKEN + token)


def touch_token(token: str) -> None:
    """滑动续期：30 分钟无操作才过期（F2）。"""
    client().expire(K_TOKEN + token, SESSION_TTL)


def drop_token(token: str) -> None:
    client().delete(K_TOKEN + token)


# ---------------- 在线状态 ----------------
def mark_online(nick: str, ts: float) -> None:
    c = client()
    pipe = c.pipeline(transaction=False)
    pipe.sadd(K_ONLINE, nick)
    pipe.hset(K_ACTIVE, nick, f"{ts:.3f}")
    pipe.execute()


def commit_message(msg: dict, ts: float) -> None:
    """发送路径的写操作合并成一次管道往返：热窗口 + 裁长 + 归档入队 + 在线状态。"""
    c = client()
    pipe = c.pipeline(transaction=False)
    pipe.lpush(K_HOT, json.dumps(msg, ensure_ascii=False))
    pipe.ltrim(K_HOT, 0, HEAT_WINDOW - 1)
    pipe.rpush(K_QUEUE, json.dumps(msg, ensure_ascii=False))
    pipe.sadd(K_ONLINE, msg["nick"])
    pipe.hset(K_ACTIVE, msg["nick"], f"{ts:.3f}")
    pipe.execute()


def touch_and_mark(token: str, nick: str, ts: float, ttl: int) -> None:
    c = client()
    pipe = c.pipeline(transaction=False)
    pipe.expire(K_TOKEN + token, ttl)
    pipe.sadd(K_ONLINE, nick)
    pipe.hset(K_ACTIVE, nick, f"{ts:.3f}")
    pipe.execute()


def clear_online(nick: str) -> None:
    c = client()
    pipe = c.pipeline(transaction=False)
    pipe.srem(K_ONLINE, nick)
    pipe.hdel(K_ACTIVE, nick)
    pipe.execute()


def online_snapshot(timeout: int):
    """返回 (在线昵称列表, 已过期昵称列表)。仅 50 人规模，HGETALL 足够。"""
    import time
    c = client()
    now = time.time()
    active = c.hgetall(K_ACTIVE)
    alive, stale = [], []
    for nick, ts in active.items():
        (alive if now - float(ts) <= timeout else stale).append(nick)
    return sorted(alive), stale


# ---------------- 热消息窗口 ----------------
def push_hot(msg: dict) -> None:
    """LPUSH + LTRIM 一次管道完成，窗口长度恒不超过 HEAT_WINDOW（F7）。"""
    c = client()
    pipe = c.pipeline(transaction=False)
    pipe.lpush(K_HOT, json.dumps(msg, ensure_ascii=False))
    pipe.ltrim(K_HOT, 0, HEAT_WINDOW - 1)
    pipe.execute()


def hot_messages(limit: int = HEAT_WINDOW):
    raw = client().lrange(K_HOT, 0, limit - 1)
    return [json.loads(x) for x in raw]


def hot_len() -> int:
    return int(client().llen(K_HOT))


def replace_hot(msgs_newest_first) -> None:
    """重建热窗口：整体覆盖，保证与 MySQL 最近 200 条一致。"""
    c = client()
    pipe = c.pipeline(transaction=False)
    pipe.delete(K_HOT)
    if msgs_newest_first:
        pipe.rpush(K_HOT, *[json.dumps(m, ensure_ascii=False) for m in msgs_newest_first])
    pipe.execute()


# ---------------- 限流与序号 ----------------
def try_rate(nick: str, content_hash: str, window: int):
    """SET NX EX 单命令：存在即被限流，剩余秒数直接取 TTL。"""
    key = f"{K_RATE}{nick}:{content_hash}"
    c = client()
    if c.set(key, "1", nx=True, ex=window):
        return True, 0
    return False, max(int(c.ttl(key)), 0)


def next_seq(nick: str) -> int:
    return int(client().incr(K_SEQ + nick))


def reset_seq(nick: str, value: int) -> None:
    client().set(K_SEQ + nick, value)


# ---------------- 归档队列 ----------------
def enqueue_archive(msg: dict) -> None:
    client().rpush(K_QUEUE, json.dumps(msg, ensure_ascii=False))


def peek_queue(n: int):
    return client().lrange(K_QUEUE, 0, n - 1)


def trim_queue(n: int) -> None:
    client().ltrim(K_QUEUE, n, -1)


def queue_len() -> int:
    return int(client().llen(K_QUEUE))


# ---------------- 降级标记 ----------------
def set_mysql_down(seconds: int = 5) -> None:
    client().setex(K_DOWN, seconds, "1")


def mysql_down() -> bool:
    return bool(client().exists(K_DOWN))


def clear_mysql_down() -> None:
    client().delete(K_DOWN)