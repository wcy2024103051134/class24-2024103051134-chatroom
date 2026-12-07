"""视图层：只做渲染、Cookie 读写与表单校验提示，不出现任何存储客户端调用。"""
import os
import sys
import time

from flask import (Flask, jsonify, make_response, redirect, render_template,
                   request, url_for)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config as C            # noqa: E402
import services as S          # noqa: E402
import redis_store as R       # noqa: E402
import mysql_store as M       # noqa: E402

TOKEN_COOKIE = "chat_token"


def create_app():
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["JSON_AS_ASCII"] = False
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-only-key")

    S.start_worker()

    # ---------------- 视图层内部的 Cookie 会话辅助 ----------------
    def me():
        return S.current_user(request.cookies.get(TOKEN_COOKIE))

    def page(name, **ctx):
        resp = make_response(render_template(name, **ctx))
        resp.headers["Cache-Control"] = "no-store"
        return resp

    # ---------------- 路由 ----------------
    @app.get("/")
    def index():
        return redirect(url_for("chat" if me() else "login"))

    @app.get("/login", endpoint="login")
    def login_page():
        if me():
            return redirect(url_for("chat"))
        return page("login.html", nick_max=C.NICK_MAX_LEN)

    @app.post("/login")
    def do_login():
        nick = request.form.get("nick", "")
        try:
            token = S.login(nick, request.remote_addr or "-")
        except S.BizError as e:
            return page("login.html", nick_max=C.NICK_MAX_LEN,
                        error=e.message, nick=nick), e.code
        resp = redirect(url_for("chat"))
        resp.set_cookie(TOKEN_COOKIE, token, httponly=True, samesite="Lax",
                        max_age=None)          # 会话 Cookie：关闭浏览器即失效
        return resp

    @app.post("/logout")
    def do_logout():
        nick = me()
        token = request.cookies.get(TOKEN_COOKIE)
        if nick:
            S.logout(token, nick, request.remote_addr or "-")
        resp = redirect(url_for("login"))
        resp.delete_cookie(TOKEN_COOKIE)
        return resp

    @app.get("/chat")
    def chat():
        nick = me()
        if not nick:
            return redirect(url_for("login"))
        msgs, hit_source = S.read_hot(C.PAGE_SIZE)
        return page("chat.html", nick=nick, msgs=msgs,
                    online=S.presence(), degraded=R.mysql_down(),
                    heat=R.hot_len(), window=C.HEAT_WINDOW)

    @app.get("/history")
    def history():
        nick = me()
        if not nick:
            return redirect(url_for("login"))
        cur = request.args.get("cursor", type=int)
        rows, next_cursor, has_more = S.read_history(cur, C.PAGE_SIZE)
        return page("history.html", nick=nick, rows=rows,
                    next_cursor=next_cursor, has_more=has_more)

    # ---------------- JSON 接口（前端轮询） ----------------
    @app.post("/api/send")
    def api_send():
        nick = me()
        if not nick:
            return jsonify(ok=False, error="登录已过期，请重新登录"), 401
        try:
            msg = S.send_message(nick, request.json.get("content", "") if request.is_json
                                 else request.form.get("content", ""))
        except S.BizError as e:
            return jsonify(ok=False, error=e.message), e.code
        return jsonify(ok=True, msg=msg)

    @app.get("/api/messages")
    def api_messages():
        if not me():
            return jsonify(ok=False, error="未登录"), 401
        msgs, _ = S.read_hot(C.PAGE_SIZE)
        return jsonify(ok=True, msgs=msgs, heat=R.hot_len(),
                       degraded=R.mysql_down())

    @app.get("/api/online")
    def api_online():
        if not me():
            return jsonify(ok=False, error="未登录"), 401
        alive = S.presence()
        return jsonify(ok=True, count=len(alive), nicks=alive)

    @app.get("/api/stats")
    def api_stats():
        """只给报告/答辩用的观测口，不参与业务。"""
        return jsonify(ok=True, heat=R.hot_len(), queue=R.queue_len(),
                       worker=S.worker_state(), mysql_down=R.mysql_down(),
                       ts=time.time())

    @app.get("/api/health")
    def api_health():
        return jsonify(redis=bool(R.client().ping()),
                       mysql=M.ping(), degraded=R.mysql_down())

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)