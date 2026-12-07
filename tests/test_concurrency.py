"""F1 / N1：昵称并发唯一性——10 线程同时登录同一昵称，只允许 1 次成功。"""
import sys
import threading

import common as T

results = []
lock = threading.Lock()


def worker(nick, bar):
    s = T.new_session()
    bar.wait()
    code, _ = T.login(s, nick)
    with lock:
        results.append(code)


def main(nick="并发测试员", rounds=5):
    T.show(f"F1/N1 并发登录同一昵称（{rounds} 轮，每轮 10 线程同时提交）")
    all_ok = True
    for i in range(rounds):
        name = nick if rounds == 1 else f"{nick}{i + 1}"
        results.clear()
        bar = threading.Barrier(10)
        ts = [threading.Thread(target=worker, args=(name, bar)) for _ in range(10)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        ok_cnt = sum(1 for c in results if c == 302)
        bad_cnt = sum(1 for c in results if c == 409)
        other = [c for c in results if c not in (302, 409)]
        print(f"第 {i + 1} 轮「{name}」：302(成功)={ok_cnt}  409(拒绝)={bad_cnt}  其他={other}")
        all_ok &= (ok_cnt == 1 and bad_cnt == 9 and not other)
    import pymysql
    import config as C
    conn = pymysql.connect(host=C.MYSQL["host"], port=C.MYSQL["port"], user=C.MYSQL["user"],
                           password=C.MYSQL["password"], database=C.MYSQL["database"],
                           charset="utf8mb4")
    with conn.cursor() as cur:
        cur.execute("SELECT nick, COUNT(*) AS c FROM account GROUP BY nick")
        rows = cur.fetchall()
    conn.close()
    print("账号表内容（昵称, 行数）：", rows)
    import redis_store as R
    print(f"Redis 昵称集合基数：{R.client().scard('chat:nick:pool')}")
    ok = all_ok and len(rows) == rounds and all(r[1] == 1 for r in rows)
    print(f"结论：{T.verdict(ok)}  判据：每轮 10 次并发登录仅 1 次成功，账号表每个昵称仅 1 行")
    return ok


if __name__ == "__main__":
    T.reset_all()
    sys.exit(0 if main(rounds=int(sys.argv[1]) if len(sys.argv) > 1 else 10) else 1)