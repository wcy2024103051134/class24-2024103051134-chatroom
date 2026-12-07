"""测试公共工具：会话、数据清空、百分位统计。"""
import os
import statistics
import sys

import pymysql
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

import config as C          # noqa: E402
import redis_store as R     # noqa: E402

BASE = os.getenv("BASE_URL", "http://127.0.0.1:5000")


def new_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": "chatroom-test/1.0"})
    return s


def login(s: requests.Session, nick: str):
    r = s.post(f"{BASE}/login", data={"nick": nick}, allow_redirects=False, timeout=10)
    return r.status_code, r


def send(s: requests.Session, content: str):
    r = s.post(f"{BASE}/api/send", json={"content": content}, timeout=10)
    return r.status_code, r.json()


def reset_all():
    """清空两库，使每轮测试从同一基线出发。"""
    c = pymysql.connect(host=C.MYSQL["host"], port=C.MYSQL["port"],
                        user=C.MYSQL["user"], password=C.MYSQL["password"],
                        database=C.MYSQL["database"], charset="utf8mb4")
    with c.cursor() as cur:
        cur.execute("SET FOREIGN_KEY_CHECKS=0")
        cur.execute("TRUNCATE TABLE message")
        cur.execute("TRUNCATE TABLE audit_log")
        cur.execute("TRUNCATE TABLE account")
        cur.execute("SET FOREIGN_KEY_CHECKS=1")
    c.commit()
    c.close()
    R.client().flushdb()


def wait_drain(timeout=25.0):
    """等待归档队列排空且库内条数稳定，避免异步落库干扰对账类断言。"""
    import time
    t0 = time.time()
    last = -1
    while time.time() - t0 < timeout:
        n = count_messages()
        if R.queue_len() == 0 and n == last:
            return n
        last = n
        time.sleep(0.4)
    return last


def count_messages():
    import pymysql
    c = pymysql.connect(host=C.MYSQL["host"], port=C.MYSQL["port"],
                        user=C.MYSQL["user"], password=C.MYSQL["password"],
                        database=C.MYSQL["database"], charset="utf8mb4")
    with c.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM message")
        n = cur.fetchone()[0]
    c.close()
    return n


def p95(xs):
    if not xs:
        return 0.0
    xs = sorted(xs)
    k = max(int(round(0.95 * (len(xs) - 1))), 0)
    return xs[k]


def show(title):
    print("\n" + "=" * 66)
    print(title)
    print("=" * 66)


def verdict(ok: bool) -> str:
    return "PASS" if ok else "FAIL"