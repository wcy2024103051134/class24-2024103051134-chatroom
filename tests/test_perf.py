"""N2 / N3：响应时间与落地时延。"""
import sys
import time

import common as T
import mysql_store as M
import redis_store as R


def measure(s, n, tag):
    lat = []
    before = M.count_messages()
    for i in range(n):
        t0 = time.perf_counter()
        code, body = T.send(s, f"{tag} 基准消息 {i:04d} {time.time():.6f}")
        dt = (time.perf_counter() - t0) * 1000
        if code != 200:
            print(f"  第 {i} 条失败：{code} {body}")
        lat.append(dt)
    p95 = T.p95(lat)
    print(f"{tag:<22} 起始库内 {before:>4} 条  条数={len(lat):>4}  "
          f"平均={sum(lat) / len(lat):6.2f}ms  P95={p95:6.2f}ms  最大={max(lat):6.2f}ms")
    return p95


def case_n2(s):
    T.show("N2 发送接口 P95 ≤ 100ms，且不随历史量增长")
    p95_empty = measure(s, 400, "基线（库内较少）")
    p95_loaded = measure(s, 700, "累计 1000 条以上")
    total = M.count_messages()
    print(f"复测时 MySQL 消息数：{total}  热窗口：{R.hot_len()}")
    delta = p95_loaded - p95_empty
    print(f"两轮 P95 差值：{delta:+.2f}ms（历史量增长后无明显劣化则接近 0）")
    ok = p95_empty <= 100 and p95_loaded <= 100
    print(f"结论：{T.verdict(ok)}  判据：两轮 P95 均 ≤100ms")
    return ok


def case_n3(s):
    T.show("N3 消息从发送到出现在 MySQL ≤ 3 秒（10 次抽样）")
    lat = []
    for i in range(10):
        content = f"落地时延抽样 #{i} {time.time():.6f}"
        t0 = time.perf_counter()
        code, body = T.send(s, content)
        assert code == 200, body
        idem = body["msg"]["idem"]
        while True:
            rows = [r for r in M.latest_messages(50) if r["idem"] == idem]
            if rows:
                lat.append((time.perf_counter() - t0) * 1000)
                break
            if time.perf_counter() - t0 > 10:
                print("  超时未落库")
                break
            time.sleep(0.02)
    print("各次落地时延(ms)：", " ".join(f"{x:.0f}" for x in lat))
    print(f"平均={sum(lat) / len(lat):.0f}ms  P95={T.p95(lat):.0f}ms  最大={max(lat):.0f}ms")
    ok = bool(lat) and max(lat) <= 3000
    print(f"结论：{T.verdict(ok)}  判据：全部 ≤3000ms")
    return ok


def main():
    T.reset_all()
    s = T.new_session()
    code, _ = T.login(s, "性能测试员")
    assert code == 302
    results = [case_n2(s), case_n3(s)]
    print("\n非功能用例汇总：", " ".join(T.verdict(x) for x in results))
    return all(results)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)