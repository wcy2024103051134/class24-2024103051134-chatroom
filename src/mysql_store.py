"""MySQL 连接与持久化语句：持久服务层只允许调用这里的函数。"""
import pymysql
from pymysql.cursors import DictCursor

from config import MYSQL


def connect():
    return pymysql.connect(cursorclass=DictCursor, **MYSQL)


# ---------------- 账号表 ----------------
def create_account(nick: str):
    """唯一约束是昵称唯一性的最终裁决者（A3）。"""
    sql = ("INSERT INTO account(nick, created_at, last_login_at, status) "
           "VALUES(%s, NOW(3), NOW(3), 1)")
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, (nick,))
        conn.commit()
        return True
    except pymysql.err.IntegrityError:
        conn.rollback()
        return False
    finally:
        conn.close()


def get_account(nick: str):
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT nick, created_at, last_login_at, status "
                        "FROM account WHERE nick=%s", (nick,))
            return cur.fetchone()
    finally:
        conn.close()


def touch_login(nick: str) -> None:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE account SET last_login_at=NOW(3) WHERE nick=%s", (nick,))
        conn.commit()
    finally:
        conn.close()


def all_nicks():
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT nick FROM account ORDER BY created_at")
            return [r["nick"] for r in cur.fetchall()]
    finally:
        conn.close()


def count_accounts() -> int:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS c FROM account")
            return cur.fetchone()["c"]
    finally:
        conn.close()


# ---------------- 消息表 ----------------
def archive_batch(msgs) -> int:
    """幂等归档：idem_key 唯一索引 + INSERT IGNORE，重复投递被丢弃。"""
    if not msgs:
        return 0
    sql = ("INSERT IGNORE INTO message(idem_key, nick, seq, content, send_time) "
           "VALUES(%s, %s, %s, %s, %s)")
    rows = [(m["idem"], m["nick"], m["seq"], m["content"],
             m["ts_dt"]) for m in msgs]
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.executemany(sql, rows)
            affected = cur.rowcount
        conn.commit()
        return affected
    finally:
        conn.close()


def max_seq_map():
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT nick, MAX(seq) AS mx FROM message GROUP BY nick")
            return {r["nick"]: int(r["mx"]) for r in cur.fetchall()}
    finally:
        conn.close()


def count_messages() -> int:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS c FROM message")
            return cur.fetchone()["c"]
    finally:
        conn.close()


def latest_messages(limit: int):
    """回源用：最近 N 条，返回"新到旧"。"""
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT idem_key AS idem, nick, seq, content, send_time "
                "FROM message ORDER BY id DESC LIMIT %s", (limit,))
            return cur.fetchall()
    finally:
        conn.close()


def history_page(cursor_id, size: int):
    """键集分页（WHERE id < cursor）：翻页不重不漏，且随历史增长不退化。"""
    conn = connect()
    try:
        with conn.cursor() as cur:
            if cursor_id is None:
                cur.execute(
                    "SELECT id, nick, seq, content, send_time FROM message "
                    "ORDER BY id DESC LIMIT %s", (size,))
            else:
                cur.execute(
                    "SELECT id, nick, seq, content, send_time FROM message "
                    "WHERE id < %s ORDER BY id DESC LIMIT %s", (cursor_id, size))
            return cur.fetchall()
    finally:
        conn.close()


def min_message_id():
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT MIN(id) AS m FROM message")
            return cur.fetchone()["m"]
    finally:
        conn.close()


# ---------------- 审计表 ----------------
def write_audit(nick: str, action: str, ip: str) -> None:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO audit_log(nick, action, ip, created_at) "
                "VALUES(%s, %s, %s, NOW(3))", (nick, action, ip))
        conn.commit()
    finally:
        conn.close()


def ping() -> bool:
    try:
        conn = connect()
        conn.ping(reconnect=False)
        conn.close()
        return True
    except Exception:
        return False