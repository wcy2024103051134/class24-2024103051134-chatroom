"""演示/答辩前一键清空：MySQL 三表 TRUNCATE + Redis FLUSHDB。

用法（项目根目录）：
    .venv\\Scripts\\python.exe scripts\\reset_demo.py
之后所有昵称都可重新使用，在线、热窗口、限流标记一并清空。
"""
import os
import sys

import pymysql
import redis as redis_lib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src import config as C  # noqa: E402


def main():
    conn = pymysql.connect(host=C.MYSQL["host"], port=C.MYSQL["port"],
                           user=C.MYSQL["user"], password=C.MYSQL["password"],
                           database=C.MYSQL["database"], charset="utf8mb4")
    with conn.cursor() as cur:
        cur.execute("SET FOREIGN_KEY_CHECKS=0")
        for t in ("message", "audit_log", "account"):
            cur.execute("TRUNCATE TABLE " + t)
        cur.execute("SET FOREIGN_KEY_CHECKS=1")
    conn.commit()
    conn.close()

    r = redis_lib.Redis(host=C.REDIS["host"], port=C.REDIS["port"],
                        db=C.REDIS["db"], protocol=2)
    r.flushdb()

    print("MySQL：message / audit_log / account 已清空")
    print("Redis：db%d 已 FLUSHDB，当前 key 数 = %d" % (C.REDIS["db"], r.dbsize()))
    print("现在可以用任意昵称重新登录演示。")


if __name__ == "__main__":
    main()