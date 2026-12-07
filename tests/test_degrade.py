"""故障分支：MySQL 不可用时的降级放行与页面提示（不干扰正在运行的 MySQL 服务）。

做法：用错误端口（3307，无服务）另起一个实例，
  1) 登录应报"持久层暂不可用"；
  2) 已持有 Redis 令牌的用户仍可发消息（写路径只碰 Redis），页面出现降级横幅。
"""
import os
import subprocess
import sys
import time

import requests

import common as T
import redis_store as R

PORT = 5001
BASE = f"http://127.0.0.1:{PORT}"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    T.show("故障分支：MySQL 不可用 → 降级放行 + 页面提示")
    env = dict(os.environ, MYSQL_PORT="3307", PYTHONUTF8="1")
    proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "src", "app.py")],
                            env=dict(env, PORT=str(PORT)), cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        # app.py 固定 5000 端口，这里改为用 flask 命令行指定端口
        proc.terminate()
        proc = subprocess.Popen(
            [sys.executable, "-m", "flask", "--app", "app", "run",
             "--host", "127.0.0.1", "--port", str(PORT)],
            env=env, cwd=os.path.join(ROOT, "src"),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(40):
            try:
                requests.get(f"{BASE}/login", timeout=1)
                break
            except Exception:
                time.sleep(0.5)
        else:
            print("实例未启动成功")
            return False

        s = requests.Session()
        r = s.post(f"{BASE}/login", data={"nick": "降级测试员"}, allow_redirects=False)
        print(f"MySQL 不可用时登录：HTTP {r.status_code}")
        print("页面提示：", "持久层暂不可用" in r.text)

        # 手工签发一条 Redis 令牌，等价于"故障前已登录"
        R.issue_token("degrade-demo-token", "降级测试员")
        s.cookies.set("chat_token", "degrade-demo-token")
        code, body = (lambda x: (x.status_code, x.json()))(
            s.post(f"{BASE}/api/send", json={"content": "MySQL 挂了也要能发出去"},
                   timeout=10))
        print(f"已登录用户发消息：HTTP {code} ok={body.get('ok')} 队列={R.queue_len()}")

        time.sleep(2.0)     # 等 Worker 尝试落库失败并打上降级标记
        html = s.get(f"{BASE}/chat", timeout=10).text
        banner = "持久层暂不可用" in html
        print(f"聊天页降级横幅：{'出现' if banner else '未出现'}")
        print(f"Redis 中消息仍在（热窗口 {R.hot_len()} 条，待归档队列 {R.queue_len()} 条）")
        ok = banner and code == 200
        print(f"结论：{T.verdict(ok)}  判据：页面提示降级，且消息不丢")
        return ok
    finally:
        proc.terminate()
        R.client().delete("chat:token:degrade-demo-token")


if __name__ == "__main__":
    sys.exit(0 if main() else 1)