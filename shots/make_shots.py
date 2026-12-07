"""生成报告用截图：真实浏览器（本机 Edge）访问本机运行的服务，逐张抓取。"""
import os
import sys
import time

import requests
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tests"))

import common as T          # noqa: E402
import redis_store as R     # noqa: E402

BASE = "http://127.0.0.1:5000"
OUT = os.path.join(ROOT, "shots")
os.makedirs(OUT, exist_ok=True)

SEED = [
    ("翁城曜", "双库都起来了，MySQL 3306、Redis 6379 都在跑。"),
    ("张晓明", "建表脚本执行完了，message 表的幂等键唯一索引建成功。"),
    ("李思远", "昵称占位我用 SADD 做的，一条命令同时判重和占位。"),
    ("翁城曜", "刷屏判定也是单命令，SET NX EX 120，重复内容直接拿到剩余 TTL。"),
    ("张晓明", "热窗口 LPUSH 之后立刻 LTRIM 0 199，长度压得住。"),
    ("李思远", "历史翻页走的键集分页，id < cursor，翻三页没有重复。"),
    ("翁城曜", "归档 Worker 批量 50 条 INSERT IGNORE，重复投递会被丢掉。"),
    ("张晓明", "刚清了一次 Redis，重建脚本跑完对账差异是 0。"),
    ("李思远", "在线状态用哈希存活跃时间，超过 10 分钟就清掉。"),
    ("翁城曜", "今天的进度差不多了，明天把并发脚本再压一轮。"),
]


def login_api(nick):
    s = requests.Session()
    s.post(f"{BASE}/login", data={"nick": nick}, allow_redirects=False)
    return s


def main():
    T.reset_all()
    # 另外两个在线用户（真实登录，仅供在线列表展示）
    s2, s3 = login_api("张晓明"), login_api("李思远")

    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        page = b.new_page(viewport={"width": 1280, "height": 860})

        # 1) 登录页
        page.goto(f"{BASE}/login")
        page.wait_for_timeout(400)
        page.screenshot(path=os.path.join(OUT, "01-登录页.png"))

        # 2) 登录进入聊天室
        page.fill('input[name="nick"]', "翁城曜")
        page.click('button[type="submit"]')
        page.wait_for_timeout(800)
        page.screenshot(path=os.path.join(OUT, "02-聊天室-初始.png"))

        # 3) 先灌入批量消息（验证热窗口与历史翻页），再发对话，保证首屏是真实对话
        page.evaluate("""async () => {
            for (let i = 1; i <= 45; i++) {
              await fetch('/api/send', {method:'POST',
                headers:{'Content-Type':'application/json'},
                body: JSON.stringify({content:'补充测试消息 #' + i + '：用于验证热窗口容量与历史翻页。'})});
            }}""")
        for i, (nick, text) in enumerate(SEED):
            sess = {"翁城曜": None, "张晓明": s2, "李思远": s3}[nick]
            if sess is None:
                page.evaluate("""async (t) => {
                    await fetch('/api/send', {method:'POST',
                      headers:{'Content-Type':'application/json'},
                      body: JSON.stringify({content:t})});}""", text)
            else:
                sess.post(f"{BASE}/api/send", json={"content": text})
            time.sleep(0.06)

        page.wait_for_timeout(600)
        page.reload()
        page.wait_for_timeout(700)
        page.screenshot(path=os.path.join(OUT, "03-聊天室-多人在线.png"))

        # 4) 输入区与 500 字计数
        page.fill("#content", "这条用来演示输入区状态与字数统计。")
        page.wait_for_timeout(300)
        page.screenshot(path=os.path.join(OUT, "04-输入区字数统计.png"))

        # 5) 限流提示：连续发同一条内容
        page.fill("#content", "重复内容限流演示")
        page.click("#send-form button[type='submit']")
        page.wait_for_timeout(500)
        page.fill("#content", "重复内容限流演示")
        page.click("#send-form button[type='submit']")
        page.wait_for_timeout(700)
        page.screenshot(path=os.path.join(OUT, "05-重复内容限流提示.png"))

        # 6) 历史第一页
        page.click("text=查看历史消息")
        page.wait_for_timeout(600)
        page.screenshot(path=os.path.join(OUT, "06-历史翻页-第1页.png"))

        # 7) 翻到最早一页
        for _ in range(10):
            link = page.query_selector("a:has-text('更早的 20 条')")
            if not link:
                break
            link.click()
            page.wait_for_timeout(350)
        page.screenshot(path=os.path.join(OUT, "07-历史翻页-最早一页提示.png"))

        # 8) 降级页面（MySQL 不可用的真实分支界面）
        R.set_mysql_down(120)
        page.goto(f"{BASE}/chat")
        page.wait_for_timeout(700)
        page.screenshot(path=os.path.join(OUT, "08-降级提示.png"))
        R.clear_mysql_down()

        b.close()
    print("截图完成：", sorted(os.listdir(OUT)))


if __name__ == "__main__":
    main()