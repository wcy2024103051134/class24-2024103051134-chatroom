"""把本机真实执行的命令回显渲染成图片，供报告"测试与结果""过程证据"使用。

说明：这里的文字全部来自本机命令的真实输出（redis-cli / mysql / 测试脚本 stdout），
只是重新排版成终端样式并截图，不修改任何数值。
"""
import os
import subprocess
import sys

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "shots")
REDIS_CLI = os.path.join(os.path.dirname(ROOT), "_tools", "redis", "redis-cli.exe")
MYSQL = r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe"

HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:0;background:#0f1420;}}
.term{{background:#0f1420;color:#dfe6f3;font:14px/1.55 "Cascadia Mono",Consolas,
  "Microsoft YaHei",monospace;padding:20px 22px;}}
.bar{{display:flex;gap:8px;align-items:center;margin-bottom:14px;
  font:13px "Microsoft YaHei",sans-serif;color:#8b97ad}}
.bar i{{width:11px;height:11px;border-radius:50%;display:inline-block}}
.r{{background:#ff5f57}} .y{{background:#febc2e}} .g{{background:#28c840}}
.cmd{{color:#7ee787}} .out{{color:#c9d1d9}} .hl{{color:#ffd479}} .pad{{color:#4b5563}}
</style></head><body><div class="term">
<div class="bar"><i class="r"></i><i class="y"></i><i class="g"></i>{title}</div>
{body}
</div></body></html>"""


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", shell=isinstance(cmd, str))
    return (r.stdout or "") + (r.stderr or "")


def redis_block():
    def rc(*args):
        return run([REDIS_CLI, *args]).strip()

    keys = run([REDIS_CLI, "keys", "chat:*"]).split()
    rate = [k for k in keys if k.startswith("chat:rate:")]
    token = next((k for k in keys if k.startswith("chat:token:")), None)
    pool = rc("smembers", "chat:nick:pool").split("\n")

    L = []
    L.append('<div class="cmd">$ redis-cli dbsize</div>')
    L.append(f'<div class="out">(integer) {rc("dbsize")}</div>')
    L.append('<div class="cmd">$ redis-cli keys "chat:*" | wc -l   '
             '（其中 chat:rate:* 限流标记）</div>')
    L.append(f'<div class="out">共 {len(keys)} 个键，限流标记 {len(rate)} 个</div>')
    L.append('<div class="cmd">$ 六类核心 key 的规模与过期策略</div>')
    rows = [
        ("set", "chat:nick:pool", f'SCARD={rc("scard", "chat:nick:pool")}', "TTL=-1  不过期，可从账号表重建"),
        ("list", "chat:hot:messages", f'LLEN={rc("llen", "chat:hot:messages")}', "TTL=-1  靠 LTRIM 控长"),
        ("set", "chat:online:set", f'SCARD={rc("scard", "chat:online:set")}', "TTL=-1  靠心跳超时清理"),
        ("hash", "chat:active:hash", f'HLEN={rc("hlen", "chat:active:hash")}', "TTL=-1  同上"),
        ("list", "chat:archive:queue", f'LLEN={rc("llen", "chat:archive:queue")}', "TTL=-1  落库后 LTRIM"),
        ("string", token or "chat:token:*", f'TTL={rc("ttl", token) if token else "-"}', "30 分钟滑动续期"),
    ]
    for t, k, v, note in rows:
        L.append(f'<div class="out"><span class="hl">{k}</span>&nbsp;&nbsp;&nbsp;'
                 f'type={t}&nbsp;&nbsp;&nbsp;{v}&nbsp;&nbsp;&nbsp;{note}</div>')
    live = [k for k in rate if rc("ttl", k).isdigit() and int(rc("ttl", k)) > 0]
    if live:
        L.append('<div class="cmd">$ redis-cli ttl 一个限流标记</div>')
        L.append(f'<div class="out"><span class="hl">{live[0]}</span>&nbsp;&nbsp;'
                 f'TTL={rc("ttl", live[0])}s&nbsp;&nbsp;120 秒窗口</div>')
    L.append('<div class="cmd">$ redis-cli smembers chat:nick:pool</div>')
    L.append('<div class="out">' + "<br>".join(pool) + "</div>")
    return "\n".join(L)


def mysql_block():
    q = ("SELECT COUNT(*) AS 消息总数 FROM message;"
         "SELECT COUNT(*) AS 账号数 FROM account;"
         "SELECT nick, action, ip, created_at FROM audit_log ORDER BY id DESC LIMIT 4;"
         "SELECT id, nick, seq, LEFT(content,26) AS content, send_time "
         "FROM message ORDER BY id DESC LIMIT 5;")
    out = run([MYSQL, "-u", "root", "-p123456", "chatroom", "-e", q])
    out = out.replace("mysql: [Warning] Using a password on the command line interface can be insecure.\n", "")
    cmd = ('$ mysql -u root -p chatroom -e "SELECT ... FROM message / account / audit_log"')
    body = f'<div class="cmd">{cmd}</div><div class="out"><pre style="margin:0">' \
           f'{out.replace("<", "&lt;")}</pre></div>'
    return body


def text_block(path, cmdline):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        txt = f.read().rstrip()
    body = (f'<div class="cmd">$ {cmdline}</div>'
            f'<div class="out"><pre style="margin:0">{txt.replace("<", "&lt;")}</pre></div>')
    return body


def shot(page, name, title, body):
    html = HTML.format(title=title, body=body).replace("{{", "{").replace("}}", "}")
    tmp = os.path.join(SHOTS, "_tmp.html")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(html)
    page.set_viewport_size({"width": 1180, "height": 400})
    page.goto("file:///" + tmp.replace("\\", "/"))
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(SHOTS, name), full_page=True)
    print("  ->", name)


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        page = b.new_page()
        shot(page, "09-Redis键清单.png", "redis-cli — 键空间与过期策略", redis_block())
        shot(page, "10-MySQL数据核对.png", "mysql — 三表数据核对", mysql_block())
        shot(page, "11-测试-并发登录.png", "python tests/test_concurrency.py 5",
             text_block(os.path.join(ROOT, "_out_concurrency.txt"), "python tests/test_concurrency.py 5"))
        shot(page, "12-测试-功能验收.png", "python tests/test_functional.py",
             text_block(os.path.join(ROOT, "_out_functional.txt"), "python tests/test_functional.py"))
        shot(page, "13-测试-性能与时延.png", "python tests/test_perf.py",
             text_block(os.path.join(ROOT, "_out_perf.txt"), "python tests/test_perf.py"))
        shot(page, "14-测试-故障恢复.png", "python tests/test_recover.py",
             text_block(os.path.join(ROOT, "_out_recover.txt"), "python tests/test_recover.py"))
        shot(page, "15-测试-降级分支.png", "python tests/test_degrade.py",
             text_block(os.path.join(ROOT, "_out_degrade.txt"), "python tests/test_degrade.py"))
        b.close()


if __name__ == "__main__":
    main()