"""正式运行入口：用 waitress（生产级 WSGI）启动，避免开发服务器自身的请求开销。

    python run_server.py            # 默认 127.0.0.1:5000，8 线程
    python run_server.py 8080       # 指定端口
"""
import os
import sys

from waitress import serve

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, ROOT)

from app import app                     # noqa: E402

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
    print(f"chatroom 服务启动：http://127.0.0.1:{port}  threads=8")
    serve(app, host="127.0.0.1", port=port, threads=8)