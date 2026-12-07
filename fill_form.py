"""把实训报告表单里空的栏目填上（不修改已有文字，跳过“实施效果”“指导老师评价”）。

用法：python fill_form.py <源docx> <输出docx>
"""

import sys

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt

# ---------------------------------------------------------------- 内容

MUBIAO = [
    "1．掌握 Redis 五种基础数据结构（String、Hash、List、Set、Sorted Set）的选型依据与常用命令，"
    "能用其解决昵称去重、会话保持、消息读写、刷屏限流等典型问题。",
    "2．划清“实时状态”与“持久事实”的边界：昵称、历史消息、登录审计进 MySQL；"
    "在线集合、活跃时间、热消息窗口、限流标记留在 Redis；令牌与在线状态属可丢弃数据。",
    "3．说明旁路缓存（Cache-Aside）与写后异步落库（Write-Behind）在什么条件下会读到旧数据，"
    "并给出实测时延与丢失窗口。",
    "4．在“Redis 被清空”“MySQL 不可用”两种故障下给出重建与降级方案，并用脚本证明恢复结果。",
    "5．产出可运行的聊天室网站一份（需求 F1~F7、N1~N4 全部达标），并按指导书完成 GitHub 仓库交付。",
]

JIANCEDIAN = [
    "按指导书 A1~A4、F1~F7、N1~N4 设置以下监测点，逐项留证（截图见提交材料 shots 目录）：",
    "① 昵称原子占位：并发 10 次登录同一昵称仅 1 次成功，账号表仅 1 行；",
    "② 会话保持：删除令牌后访问聊天室跳回登录页，30 分钟无操作失效；",
    "③ 消息展示与分页：首屏最近 20 条，历史每页 20 条，连续翻 3 页不重不漏，最早一页有提示；",
    "④ 发送与限流：单条 ≤500 字，同昵称 120 秒内重复内容被拒并提示剩余秒数；",
    "⑤ 在线用户：双窗口验证进出与 10 分钟无活动清理；",
    "⑥ 容量控制：发 300 条后热窗口长度不超过 200，更早消息只能从 MySQL 查；",
    "⑦ 性能：发送接口 P95 ≤100 ms 且不随历史量增长，落地时延 ≤3 秒；",
    "⑧ 可恢复性：清空 Redis 后脚本重建，与 MySQL 对账差异为 0；",
    "⑨ 降级：停掉 MySQL 后页面出现降级横幅，消息仍可发送；",
    "⑩ 架构约束：视图层无任何存储客户端调用，一切“判断+写入”为单条命令；",
    "⑪ 交付：GitHub 公开仓库、目录结构五件套齐全、有意义提交不少于 6 次。",
]

TIAOJIAN = [
    "硬件：个人笔记本电脑一台（Windows 11，CPU 双核 2.0 GHz 以上，内存 8 GB，可用磁盘 60 GB），"
    "需同时运行 MySQL、Redis、Python 虚拟环境与浏览器。",
    "软件：Trae（AI IDE）、Git 2.56、GitHub 账号；Python 3.13 + venv，Flask 2.3、pymysql、redis-py；"
    "MySQL 8.0.44（服务 MySQL80，本机 3306）、Redis 5.0.14（本机 6379，含 redis-cli）；Chrome / Edge 浏览器。",
    "数据与网络：本机建库 chatroom（utf8mb4），按 sql/schema.sql 建三表两索引再灌初始数据；"
    "可访问 github.com，推送使用个人访问令牌（PAT），令牌只经命令行传入，不写入仓库。",
    "工程：项目根目录按 README、src、sql、docs、tests 组织，配置集中在 .env，"
    "用 scripts/reset_demo.py、scripts/rebuild_redis.py、scripts/verify_data.py 支持现场演示与对账。",
]

BUZHOU = [
    "第一阶段　Trae 环境搭建与双库初始化（4 课时）",
    "1．在 Trae 中新建工程，建立 src（config、redis_store、mysql_store、services、app）、templates、"
    "static、sql、docs、tests 目录，写 .gitignore 忽略 venv、__pycache__、.env、*.log、*.rdb。",
    "2．MySQL 建库 chatroom，执行 schema.sql：账号表（昵称主键、创建时间、最近登录时间、状态）、"
    "消息表（自增主键、幂等键唯一、昵称、序号、内容、发送时间，建时间索引与昵称+序号复合索引）、"
    "审计表（昵称、动作、来源 IP、时间）。",
    "3．启动 Redis，config.py 统一前缀 chat:，登记六类 key：hot:messages、online:set、nick:pool、"
    "token:*、active:hash、msgseq:*，并在文档中标注可重建 / 不可重建。",
    "第二阶段　登录、在线用户与限流（8 课时）",
    "4．昵称登录：用 SADD chat:nick:pool 的返回值做原子占位，返回 0 即重复，接口回 409 并提示；"
    "成功后 INSERT 账号表、写一条 login 审计。",
    "5．会话保持：uuid 生成令牌，SET chat:token:<token> <昵称> EX 1800，Cookie 只存令牌，"
    "每次请求校验存在性与归属，缺失即跳回登录页。",
    "6．在线状态：登录写 chat:online:set，HSET chat:active:hash 记录最近活跃时间戳，"
    "心跳刷新，后台定时任务清理 10 分钟无活动的成员；登出 SREM 并写 logout 审计。",
    "7．刷屏限流：以“昵称+内容摘要”生成键，SET NX EX 120 占位，失败即读 TTL 回显剩余秒数；"
    "全过程为单条命令，不做先读后写。",
    "第三阶段　聊天、归档与并发验证（8 课时）",
    "8．发送消息：先校验字数 ≤500 与限流，再 LPUSH 热窗口并 LTRIM 0 199 控长，"
    "同时把消息体（含幂等键）推入归档队列，接口立即返回成功。",
    "9．归档：ArchiveWorker 线程从队列取批，按幂等键做 INSERT IGNORE 批量落 MySQL，"
    "唯一索引丢弃重复，实现写后异步落库与幂等。",
    "10．读路径：首屏从 Redis 热窗口取最近 20 条，为空则回源 MySQL 并只回填最近 200 条；"
    "历史翻页直接走 MySQL 按主键游标倒序取 20 条，不经过缓存。",
    "11．测试：tests 下五组脚本分别覆盖并发登录（10×10）、功能验收 F3~F7、性能时延（P95 与累计 1000 条复测）、"
    "故障恢复（FLUSHDB 后重建并对账）、降级分支（停 MySQL 看提示），输出全部留档。",
    "第四阶段　交付与证据整理（4 课时）",
    "12．用 git 按功能分批提交（feat/fix/docs/refactor 前缀，累计 19 次），通过 PAT 以 HTTPS 推送到公开仓库；"
    "README 补齐项目简介、架构类型、数据架构说明、运行步骤、Trae 使用说明与验收对照表；"
    "整理 21 张过程截图（登录、多人在线、限流提示、历史翻页、降级横幅、Redis 键清单、MySQL 核对、"
    "并发与性能输出、架构图、源代码管理面板、GitHub 提交列表、AI 对话记录）。",
]

YAODIAN = [
    "技术要点：",
    "① “判断+写入”必须一条命令完成：昵称用 SADD 返回值、限流用 SET NX EX、令牌用带 EX 的 SET，"
    "杜绝先 GET 再 SET 的竞态。",
    "② Redis 不作唯一数据源：昵称集合、热窗口可从 MySQL 重建；令牌、在线集合、活跃时间是易失状态，"
    "丢了只影响体验不影响事实。",
    "③ 幂等键在 Redis 消息体与 MySQL 唯一索引中共用同一值，重复归档被数据库直接丢弃，"
    "因此归档可安全重试。",
    "④ 关键阈值集中写在 config.py：热窗口 200 条、单条 500 字、限流 120 秒、令牌 1800 秒、"
    "在线超时 10 分钟，避免散落在业务代码里。",
    "⑤ 降级：MySQL 异常时登录返回 503，发消息仍返回 200 并由页面顶部黄条提示“持久层暂不可用”，"
    "消息留在内存与队列，恢复后继续归档。",
    "⑥ 分页用主键游标（WHERE id < 上页最小 id ORDER BY id DESC LIMIT 20），不用 OFFSET，"
    "翻到最早一页给出明确提示。",
    "⑦ 部署用 waitress 8 线程跑 Flask 应用，日志与异常统一在服务层兜底，视图层不感知存储细节。",
]

XINDE = [
    "心得：这次实训最大的收获不是会用几条 Redis 命令，而是先想清楚“哪些数据丢了会出事”。"
    "把昵称、历史消息、审计定为不可丢，把令牌、在线集合、活跃时间定为可丢，边界一画清，"
    "后面选结构、定过期、写降级就都有了依据。反过来先写代码再想边界，改起来非常痛苦。",
    "调试中最花时间的三件事：一是 url_for 找不到端点导致 500，最后通过给路由显式指定 endpoint 解决；"
    "二是把中文键名直接传给命令行 redis-cli 会因编码问题查不到，改用 redis-py 读取才准确；"
    "三是首次推送 GitHub 时用账号口令认证失败，改用以 repo 权限的个人访问令牌才成功，"
    "并顺手把 remote 里的令牌清掉，避免口令进仓库。",
    "需要改进的地方：① 热窗口用 List 加 LTRIM 控长，多实例部署时会有并发裁剪风险，"
    "后续可换 Redis Stream 加消费者组；② 归档用进程内线程，进程被杀仍有秒级丢失窗口，"
    "应改为独立常驻 Worker 并把重试次数、告警落盘；③ 限流只按内容判重，未做频率限制，"
    "可补令牌桶；④ 页面靠轮询刷新，消息延迟取决于轮询间隔，后续可上 WebSocket；"
    "⑤ 只在一台机器上验证过，未做多实例与压力上限测试。",
]

TARGETS = [
    (0, 2, MUBIAO),
    (0, 3, JIANCEDIAN),
    (0, 4, TIAOJIAN),
    (0, 5, BUZHOU),
    (1, 0, YAODIAN),
    (1, 2, XINDE),
]


def style_paragraph(p, first_indent=False):
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.15
    pf.first_line_indent = Pt(0)
    pf.left_indent = Pt(0)
    pf.right_indent = Pt(0)
    if first_indent:
        pf.first_line_indent = Pt(21)


def add_par(cell, text, first_par=False):
    if first_par and len(cell.paragraphs) == 1 and not cell.paragraphs[0].text.strip():
        p = cell.paragraphs[0]
        for r in list(p.runs):
            r._element.getparent().remove(r._element)
    else:
        p = cell.add_paragraph()
    run = p.add_run(text)
    run.font.size = Pt(10.5)
    run.font.name = "宋体"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    style_paragraph(p)
    return p


def main(src, dst):
    d = docx.Document(src)
    for ti, ri, texts in TARGETS:
        cell = d.tables[ti].rows[ri].cells[1]
        existing_blank = len(cell.paragraphs) == 1 and not cell.paragraphs[0].text.strip()
        for i, t in enumerate(texts):
            add_par(cell, t, first_par=(existing_blank and i == 0))
        print(f"T{ti}R{ri} 写入 {len(texts)} 段")
    d.save(dst)
    print("saved", dst)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])