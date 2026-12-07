"""F3 / F4 / F5 / F6 / F7：功能需求验收。"""
import sys
import time

import common as T
import mysql_store as M
import redis_store as R

s_main = None


def case_f4(s):
    T.show("F4 发送与限流：500 字上限 + 120 秒重复内容拒绝")
    ok1 = True
    code, body = T.send(s, "x" * 501)
    print(f"发送 501 字 -> HTTP {code}  {body.get('error')}")
    ok1 &= (code == 400)

    code, body = T.send(s, "限流验证：同一条内容")
    print(f"首次发送     -> HTTP {code}  ok={body.get('ok')}")
    ok1 &= (code == 200 and body.get("ok"))

    code, body = T.send(s, "限流验证：同一条内容")
    print(f"立即重复发送 -> HTTP {code}  {body.get('error')}")
    ok1 &= (code == 429 and "秒后再发" in (body.get("error") or ""))

    # TTL 校验：剩余秒数应接近 120
    key = R.client().keys("chat:rate:*")
    ttl = R.client().ttl(key[0]) if key else -1
    print(f"限流 key={key[0] if key else None}  剩余 TTL={ttl}s")
    ok1 &= (100 <= ttl <= 120)
    print(f"结论：{T.verdict(ok1)}")
    return ok1


def case_f3(s):
    T.show("F3 消息展示：进入聊天室显示最近 20 条（造 30 条后检查首屏）")
    for i in range(1, 31):
        T.send(s, f"首屏验证消息 #{i}")
    html = s.get(f"{T.BASE}/chat", timeout=10).text
    body = html.split("<script")[0]          # 去掉前端脚本模板，只数服务端渲染的条目
    shown = body.count('class="nick"')
    print(f"页面渲染出的消息条目数：{shown}")
    ok = shown == 20
    print(f"结论：{T.verdict(ok)}  判据：首屏 20 条")
    return ok


def case_f7():
    T.show("F7 容量控制：发 300 条后热窗口不超过 200，且更早消息可从 MySQL 查")
    from datetime import datetime
    msgs = [{"idem": f"{i:032x}", "nick": "容量测试员", "seq": i,
             "content": f"容量测试第 {i} 条", "ts": time.time(),
             "ts_dt": datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]}
            for i in range(1, 301)]
    M.archive_batch(msgs)
    R.replace_hot([])                                 # 清空热窗口，模拟从零开始
    for m in msgs:                                    # 模拟真实写入顺序
        R.push_hot(m)
    drained = T.wait_drain()
    heat = R.hot_len()
    window = R.hot_messages(200)
    oldest_in_hot = window[-1]["seq"]
    newest_in_hot = window[0]["seq"]
    total_db = M.count_messages()
    print(f"Redis 热窗口长度      : {heat}")
    print(f"热窗口序号范围        : #{oldest_in_hot} ~ #{newest_in_hot}（新到旧）")
    print(f"MySQL 消息总数        : {total_db}")
    ok = heat <= 200 and total_db >= 300 and oldest_in_hot == 101
    print(f"结论：{T.verdict(ok)}  判据：窗口长度 ≤200 且历史全量可查（最早的 100 条已被挤出内存）")
    return ok


def case_f6(s):
    T.show("F6 历史翻页：每页 20 条，连续翻 3 页不重不漏，到最早一页有提示")
    total_db = T.wait_drain()
    print(f"当前 MySQL 消息总数：{total_db}（已等待归档队列排空）")
    seen, cursor, pages = [], None, 0
    for p in range(3):
        url = f"{T.BASE}/history" + (f"?cursor={cursor}" if cursor else "")
        html = s.get(url, timeout=10).text
        ids = [int(x) for x in __import__("re").findall(r"<td>(\d+)</td>", html)]
        print(f"第 {p + 1} 页：id 区间 {ids[0] if ids else '-'} ~ {ids[-1] if ids else '-'}，共 {len(ids)} 条")
        seen.extend(ids)
        pages += 1
        cursor = ids[-1] if ids else None
    uniq = len(set(seen))
    print(f"累计 {len(seen)} 条，去重后 {uniq} 条，重复 {len(seen) - uniq} 条")
    # 翻到最早一页
    while True:
        html = s.get(f"{T.BASE}/history?cursor={cursor}", timeout=10).text
        ids = [int(x) for x in __import__("re").findall(r"<td>(\d+)</td>", html)]
        if not ids:
            break
        seen.extend(ids)
        cursor = ids[-1]
    tip = "已经到最早的一页了" in html
    print(f"翻完所有页：累计 {len(seen)} 条，去重后 {len(set(seen))} 条")
    print(f"最早一页提示：{'出现' if tip else '未出现'}")
    ok = len(seen) == len(set(seen)) == total_db and tip and pages == 3
    print(f"结论：{T.verdict(ok)}  判据：3 页不重不漏 + 全量覆盖 + 最早页提示")
    return ok


def case_f5(nick="在线测试员"):
    T.show("F5 在线用户：显示人数与昵称，登出后消失，10 分钟无活动视为离线")
    base = s_main.get(f"{T.BASE}/api/online", timeout=10).json()["count"]
    print(f"基线在线人数：{base}")
    s1, s2 = T.new_session(), T.new_session()
    T.login(s1, nick)
    T.login(s2, "在线测试员B")
    d = s_main.get(f"{T.BASE}/api/online", timeout=10).json()
    print(f"两人进入后：count={d['count']} nicks={d['nicks']}")
    ok = d["count"] == base + 2

    s2.post(f"{T.BASE}/logout", timeout=10)
    d = s_main.get(f"{T.BASE}/api/online", timeout=10).json()
    print(f"B 登出后：count={d['count']} nicks={d['nicks']}")
    ok &= (d["count"] == base + 1)

    # 伪造一个 11 分钟无活动的用户，验证超时清理
    R.client().sadd("chat:online:set", "幽灵用户")
    R.client().hset("chat:active:hash", "幽灵用户", f"{time.time() - 660:.3f}")
    d = s_main.get(f"{T.BASE}/api/online", timeout=10).json()
    print(f"加入 11 分钟无活动的「幽灵用户」后：count={d['count']} nicks={d['nicks']}")
    ok &= (d["count"] == base + 1 and "幽灵用户" not in d["nicks"])
    print(f"结论：{T.verdict(ok)}")
    return ok


def main():
    global s_main
    T.reset_all()
    s_main = T.new_session()
    code, _ = T.login(s_main, "功能测试员")
    assert code == 302, code
    results = [case_f4(s_main), case_f7(), case_f3(s_main), case_f6(s_main), case_f5()]
    print("\n功能需求用例汇总：", " ".join(T.verdict(x) for x in results))
    return all(results)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)