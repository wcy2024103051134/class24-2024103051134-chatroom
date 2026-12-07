"""N4：清空 Redis 后由脚本重建，恢复结果与 MySQL 差异为 0。"""
import subprocess
import sys
import os
import time

import common as T
import mysql_store as M
import redis_store as R

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    T.show("N4 可恢复性：flushdb 清空 Redis → 重建 → 对账差异为 0")
    print(f"清空前后：账号 {M.count_accounts()} 个，消息 {M.count_messages()} 条，"
          f"热窗口 {R.hot_len()} 条")

    R.client().flushdb()
    print(f"已执行 FLUSHDB：昵称集合基数={R.client().scard('chat:nick:pool')}，"
          f"热窗口={R.hot_len()}，令牌={len(R.client().keys('chat:token:*'))}")

    py = sys.executable
    r = subprocess.run([py, os.path.join(ROOT, "scripts", "rebuild_redis.py")],
                       capture_output=True, text=True, encoding="utf-8")
    print(r.stdout.strip())
    if r.returncode != 0:
        print("重建脚本输出（stderr）：", r.stderr.strip()[-800:])

    r2 = subprocess.run([py, os.path.join(ROOT, "scripts", "rebuild_redis.py"), "--check"],
                        capture_output=True, text=True, encoding="utf-8")
    print(r2.stdout.strip())
    print(f"结论：{T.verdict(r2.returncode == 0)}  判据：对账差异合计为 0 且顺序一致")

    # 重建后令牌丢失（令牌只存在于 Redis），必须重新登录才能继续
    s = T.new_session()
    code, _ = T.login(s, f"恢复验证员{int(time.time()) % 100000}")
    print(f"重建后重新登录：HTTP {code}（302=成功；令牌在 Redis 中，清空后必须重新登录）")
    return r2.returncode == 0


if __name__ == "__main__":
    sys.exit(0 if main() else 1)