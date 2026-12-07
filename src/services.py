"""业务服务层：实时服务（Redis）与持久服务（MySQL）在此协作，视图层只调这里。"""
import hashlib
import secrets
import threading
import time
import uuid
from datetime import datetime

import pymysql

import config as C
import mysql_store as M
import redis_store as R


class BizError(Exception):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.message = message
        self.code = code


def _fmt(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S.") + f"{int(ts * 1000) % 1000:03d}"


# ===================== 登录与会话 =====================
def login(nick: str, ip: str) -> str:
    nick = (nick or "").strip()
    if not 1 <= len(nick) <= C.NICK_MAX_LEN:
        raise BizError(f"昵称长度需在 1~{C.NICK_MAX_LEN} 位之间")

    # A2：SADD 一条命令同时完成"判断是否被占用"和"占位"
    if R.occupy_nick(nick):
        try:
            # 权威层兜底：唯一约束若冲突则回滚占位，避免 Redis 脏占位
            if not M.create_account(nick):
                R.release_nick(nick)
                raise BizError("昵称已被占用，请换一个", 409)
        except BizError:
            raise
        except Exception as e:                      # MySQL 不可用 → 降级
            R.release_nick(nick)
            raise BizError(f"持久层暂不可用：{e}", 503)
    else:
        # Redis 命中占用，仍需确认权威层确有该账号（防止脏占位阻塞本人）
        try:
            if M.get_account(nick) is None:
                if M.create_account(nick):
                    pass
                else:
                    raise BizError("昵称已被占用，请换一个", 409)
            else:
                raise BizError("昵称已被占用，请换一个", 409)
        except BizError:
            raise
        except Exception:
            raise BizError("昵称已被占用，请换一个", 409)

    token = secrets.token_urlsafe(24)               # 令牌只在 Redis，可过期
    R.issue_token(token, nick)
    R.mark_online(nick, time.time())
    try:
        M.touch_login(nick)
        M.write_audit(nick, "login", ip)
    except Exception:
        pass
    return token


def current_user(token):
    if not token:
        return None
    nick = R.read_token(token)
    if not nick:
        return None
    R.touch_and_mark(token, nick, time.time(), C.SESSION_TTL)   # 滑动续期 + 心跳，一次往返
    return nick


def logout(token, nick, ip) -> None:
    R.drop_token(token)
    R.clear_online(nick)
    try:
        M.write_audit(nick, "logout", ip)
    except Exception:
        pass


# ===================== 发消息（写后异步落库） =====================
def send_message(nick: str, content: str) -> dict:
    content = (content or "").strip()
    if not content:
        raise BizError("内容不能为空")
    if len(content) > C.MSG_MAX_LEN:
        raise BizError(f"单条消息不超过 {C.MSG_MAX_LEN} 字")

    # ① 刷屏判定：SET NX EX 单条命令，先判后写不成立
    ok, remain = R.try_rate(nick, hashlib.md5(content.encode()).hexdigest(), C.RATE_WINDOW)
    if not ok:
        raise BizError(f"内容重复，请 {remain} 秒后再发", 429)

    # ② 生成幂等键与序号
    ts = time.time()
    msg = {
        "idem": uuid.uuid4().hex,                   # 与 MySQL 唯一索引共用同一值
        "nick": nick,
        "seq": R.next_seq(nick),
        "content": content,
        "ts": ts,
        "ts_dt": _fmt(ts),
    }

    # ③ 只写 Redis：一次管道完成热窗口、裁长、归档入队与在线状态
    R.commit_message(msg, ts)
    return msg


# ===================== 读热消息（旁路缓存） =====================
def read_hot(limit: int = C.PAGE_SIZE):
    msgs = R.hot_messages(C.HEAT_WINDOW)
    if msgs:
        return msgs[:limit], False
    # 未命中 → 回源 MySQL，只回填最近 200 条
    rows = M.latest_messages(C.HEAT_WINDOW)
    for r in rows:
        r["ts"] = r["send_time"].timestamp()
        r["ts_dt"] = r["send_time"].strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        r.pop("send_time", None)        # datetime 不可 JSON 序列化，回填前统一成字符串
    R.replace_hot(rows)
    return rows[:limit], True


def read_history(cursor_id, size: int = C.PAGE_SIZE):
    rows = M.history_page(cursor_id, size)
    has_more = len(rows) == size
    next_cursor = rows[-1]["id"] if rows else None
    return rows, next_cursor, has_more


# ===================== 在线状态 =====================
def presence():
    alive, stale = R.online_snapshot(C.ONLINE_TIMEOUT)
    for nick in stale:                              # 超时清理
        R.clear_online(nick)
    return alive


# ===================== 归档 Worker =====================
class ArchiveWorker(threading.Thread):
    """批量、幂等地把 Redis 新消息写入 MySQL；不修改热窗口内容。"""

    def __init__(self, batch: int = 50, interval: float = 0.25, max_rounds: int = 6):
        super().__init__(daemon=True)
        self.batch = batch
        self.interval = interval
        self.max_rounds = max_rounds
        self.stop_flag = threading.Event()
        self.archived = 0
        self.errors = 0
        self.last_latency = 0.0

    def run(self):
        while not self.stop_flag.is_set():
            try:
                self.tick()
            except Exception:
                self.errors += 1
                R.set_mysql_down()
            self.stop_flag.wait(self.interval)

    def tick(self):
        """一轮内把积压尽量排空：吞吐上限由 batch×轮数决定，避免堆压抬高落地时延。"""
        for _ in range(self.max_rounds):
            rows = R.peek_queue(self.batch)
            if not rows:
                self.reconcile()                    # 队列空时补写，覆盖中断场景
                return
            import json
            msgs = [json.loads(x) for x in rows]
            n = M.archive_batch(msgs)
            R.trim_queue(len(rows))                 # 先落库后确认，最多重复不会丢
            self.archived += max(n, 0)
            self.last_latency = time.time() - max(m["ts"] for m in msgs)
            R.clear_mysql_down()

    def reconcile(self):
        """断点补写：热窗口内 seq 大于库中最大 seq 的消息重新入库。"""
        import json
        hot = R.hot_messages(C.HEAT_WINDOW)
        if not hot:
            return
        try:
            mx = M.max_seq_map()
        except Exception:
            R.set_mysql_down()
            return
        todo = [m for m in hot if m["seq"] > mx.get(m["nick"], 0)]
        if todo:
            M.archive_batch(todo)


_worker = None


def start_worker():
    global _worker
    if _worker is None or not _worker.is_alive():
        _worker = ArchiveWorker()
        _worker.start()
    return _worker


def worker_state():
    if _worker is None:
        return {"running": False, "archived": 0, "queue": R.queue_len()}
    return {"running": _worker.is_alive(), "archived": _worker.archived,
            "queue": R.queue_len(), "errors": _worker.errors,
            "last_latency": round(_worker.last_latency, 3)}