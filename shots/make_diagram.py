"""生成报告用的架构图与写路径时序图（HTML 排版后由 Edge 截图）。"""
import os

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "shots")

CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{background:#fff;font:14px/1.5 "Microsoft YaHei",sans-serif;color:#1b2431;padding:26px}
.dg{width:900px;margin:0 auto}
.layer{border:1px solid #c9d3e3;border-radius:10px;padding:10px 14px;margin:0 0 6px;
  background:#f8fafd;display:flex;align-items:center;gap:14px}
.layer .t{font-weight:700;width:120px;flex:0 0 120px;color:#2f6fed}
.layer .d{color:#4b5563;font-size:13px}
.arrow{text-align:center;color:#94a3b8;font-size:15px;line-height:1.1;margin:2px 0}
.split{display:flex;gap:12px}
.split .layer{flex:1}
.red{background:#fff5f5;border-color:#f3c2c2}
.red .t{color:#c0392b}
.blue{background:#f3f7ff;border-color:#c3d4f3}
.green{background:#f5fbf6;border-color:#c3e5cb}
.green .t{color:#1f7a3f}
.tag{font-size:12px;color:#6b7785;margin-left:auto}
h4{font:600 13px "Microsoft YaHei";color:#6b7785;margin:14px 0 6px}
table{border-collapse:collapse;width:100%;font-size:13px}
td,th{border:1px solid #d7dfec;padding:6px 9px;text-align:left}
th{background:#eef3fb;font-weight:600}
.step{display:flex;align-items:center;gap:10px;margin-bottom:8px}
.n{flex:0 0 22px;height:22px;border-radius:50%;background:#2f6fed;color:#fff;
  font-size:12px;display:flex;align-items:center;justify-content:center}
.card{flex:1;border:1px solid #d7dfec;border-radius:8px;padding:7px 10px;background:#fbfcfe}
.card b{color:#1b2431}
.card span{color:#6b7785;font-size:12px}
.db{border-left:4px solid #1f7a3f;background:#f5fbf6}
.rd{border-left:4px solid #c0392b;background:#fff5f5}
"""

ARCH = """
<div class="dg">
  <div class="layer blue"><div class="t">浏览器</div>
    <div class="d">登录页 / 聊天室 / 历史页 · Cookie 携带令牌 · fetch 轮询（2 秒）</div></div>
  <div class="arrow">↓ HTTP（视图层不接触任何存储客户端）</div>
  <div class="layer blue"><div class="t">视图层 app.py</div>
    <div class="d">页面渲染 · Cookie 下发与读取 · 表单校验提示 · <span class="tag">禁止：直连 Redis / MySQL</span></div></div>
  <div class="arrow">↓ 函数调用</div>
  <div class="layer"><div class="t">服务层 services.py</div>
    <div class="d">登录编排 · 发送与限流 · 热消息读取 · 在线心跳 · 归档调度</div></div>
  <div class="arrow">↓ 两个方向严格分开</div>
  <div class="split">
    <div class="layer red"><div class="t">redis_store.py</div>
      <div class="d">实时服务：占位 / 令牌 / 热窗口 / 在线 / 限流<br><b>不落库、不做历史分页</b></div></div>
    <div class="layer green"><div class="t">mysql_store.py</div>
      <div class="d">持久服务：账号 / 消息 / 审计 / 键集分页<br><b>不参与毫秒级判定</b></div></div>
  </div>
  <div class="split">
    <div class="layer red"><div class="t">Redis 5.0</div>
      <div class="d">热区：会话、最近 200 条、在线状态、限流标记<br>可重建 / 可丢弃</div></div>
    <div class="layer green"><div class="t">MySQL 8.0</div>
      <div class="d">冷区：账号、全量消息、审计日志<br>权威 / 不可替代</div></div>
  </div>
  <div class="arrow">↑ 归档队列：LRANGE → INSERT IGNORE → LTRIM</div>
  <div class="layer"><div class="t">ArchiveWorker</div>
    <div class="d">后台线程：批量 50 条、幂等落库、断点补写（热窗口 seq &gt; MAX(seq)）<br>
    失败打 <code>chat:mysql:down</code> 标记 → 页面显示降级横幅</div></div>
</div>
"""

FLOW = """
<div class="dg">
  <h4>写路径（请求内，只碰 Redis）</h4>
  <div class="step"><div class="n">1</div><div class="card"><b>校验登录态</b>
    <span>GET chat:token:&lt;token&gt; → 滑动续期 EXPIRE 1800</span></div></div>
  <div class="step"><div class="n">2</div><div class="card"><b>长度与空值校验</b>
    <span>1 ≤ 长度 ≤ 500，否则 400</span></div></div>
  <div class="step"><div class="n">3</div><div class="card rd"><b>刷屏判定（单命令）</b>
    <span>SET chat:rate:&lt;nick&gt;:&lt;md5&gt; 1 NX EX 120；失败 → TTL 取剩余秒数 → 429</span></div></div>
  <div class="step"><div class="n">4</div><div class="card rd"><b>取序号</b>
    <span>INCR chat:msgseq:&lt;nick&gt; → seq</span></div></div>
  <div class="step"><div class="n">5</div><div class="card rd"><b>一次管道写入</b>
    <span>LPUSH 热窗口 · LTRIM 0 199 · RPUSH 归档队列 · SADD 在线 · HSET 活跃时间</span></div></div>
  <div class="step"><div class="n">6</div><div class="card"><b>返回 200</b>
    <span>此刻数据只在 Redis，尚未落盘</span></div></div>
  <h4>归档路径（后台线程，异步落库）</h4>
  <div class="step"><div class="n">7</div><div class="card"><b>取一批</b>
    <span>LRANGE chat:archive:queue 0 49（不删除）</span></div></div>
  <div class="step"><div class="n">8</div><div class="card db"><b>写入 MySQL</b>
    <span>INSERT IGNORE INTO message(...) —— idem_key 唯一索引去重</span></div></div>
  <div class="step"><div class="n">9</div><div class="card"><b>确认删除</b>
    <span>LTRIM 50 -1；崩溃最多重复，不会丢失</span></div></div>
  <div class="step"><div class="n">10</div><div class="card"><b>队列空时补写</b>
    <span>热窗口中 seq &gt; MAX(seq) 的消息重新入库</span></div></div>
</div>
"""


def shot(page, name, title, body):
    html = f"""<!doctype html><html><head><meta charset="utf-8">
<style>{CSS}
#wrap{{display:inline-block;background:#fff;padding:22px 26px}}
</style></head><body><div id="wrap"><h4>{title}</h4>{body}</div></body></html>"""
    tmp = os.path.join(SHOTS, "_dg.html")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(html)
    page.set_viewport_size({"width": 1100, "height": 900})
    page.goto("file:///" + tmp.replace("\\", "/"))
    page.wait_for_timeout(300)
    page.locator("#wrap").screenshot(path=os.path.join(SHOTS, name))
    print("  ->", name)


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        page = b.new_page()
        shot(page, "16-架构图.png", "", ARCH)
        shot(page, "17-写路径时序.png", "", FLOW)
        b.close()


if __name__ == "__main__":
    main()