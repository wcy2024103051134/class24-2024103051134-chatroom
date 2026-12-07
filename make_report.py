"""生成《整周实训报告》Word 文档（python-docx）。"""
import os

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(ROOT, "shots")

SONG, HEI, KAI = "宋体", "黑体", "楷体"


def font(run, name=SONG, size=12, bold=False, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = color
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)


def body(doc, text, indent=True, size=12, space_after=6, align=None, line=1.5):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = line
    pf.space_before = Pt(0)
    pf.space_after = Pt(space_after)
    if indent:
        pf.first_line_indent = Pt(size * 2)
    if align is not None:
        p.alignment = align
    else:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    r = p.add_run(text)
    font(r, SONG, size)
    return p


def h1(doc, text, level=1):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(18 if level == 1 else 12)
    pf.space_after = Pt(8 if level == 1 else 6)
    pf.line_spacing = 1.5
    pf.keep_with_next = True
    if level == 1:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(text)
        font(r, HEI, 16, True)
    elif level == 2:
        r = p.add_run(text)
        font(r, HEI, 14, True)
    else:
        r = p.add_run(text)
        font(r, HEI, 12, True)
    return p


def caption(doc, text, size=10.5, keep_next=False):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(10)
    p.paragraph_format.keep_with_next = keep_next
    r = p.add_run(text)
    font(r, SONG, size)


def set_cell(cell, text, bold=False, size=10.5, align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.15
    r = p.add_run(text)
    font(r, SONG, size, bold)


def table(doc, headers, rows, widths=None, size=10.5, head_size=10.5):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, h in enumerate(headers):
        set_cell(t.rows[0].cells[i], h, bold=True, size=head_size,
                 align=WD_ALIGN_PARAGRAPH.CENTER)
        shd = OxmlElement("w:shd")
        shd.set(qn("w:fill"), "EEF3FB")
        t.rows[0].cells[i]._tc.get_or_add_tcPr().append(shd)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            al = WD_ALIGN_PARAGRAPH.CENTER if (widths and widths[i] <= 2.2) else WD_ALIGN_PARAGRAPH.LEFT
            set_cell(cells[i], str(v), size=size, align=al)
    if widths:
        for r in t.rows:
            for i, w in enumerate(widths):
                r.cells[i].width = Cm(w)
    return t


def pic(doc, name, width_cm=14.6):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(os.path.join(SHOTS, name), width=Cm(width_cm))


def fix_tables(doc):
    """表题移到表格上方；表头跨页重复、行不跨页、整表尽量不分页。"""
    body = doc.element.body
    # 1) 表题段落上移到表格之前
    for p in list(body.findall(qn("w:p"))):
        txt = "".join(t.text or "" for t in p.iter(qn("w:t")))
        if txt.strip().startswith("表 "):
            prev = p.getprevious()
            if prev is not None and prev.tag == qn("w:tbl"):
                prev.addprevious(p)
                pPr = p.find(qn("w:pPr"))
                if pPr is None:
                    pPr = OxmlElement("w:pPr")
                    p.insert(0, pPr)
                for tag, val in (("w:spacing", None), ("w:keepNext", "1")):
                    el = pPr.find(qn(tag))
                    if el is None:
                        el = OxmlElement(tag)
                        pPr.append(el)
                    if tag == "w:keepNext":
                        el.set(qn("w:val"), "1")
                    else:
                        el.set(qn("w:before"), "120")
                        el.set(qn("w:after"), "60")
    # 2) 表格属性
    for tbl in body.findall(qn("w:tbl")):
        tblPr = tbl.find(qn("w:tblPr"))
        if tblPr is None:
            tblPr = OxmlElement("w:tblPr")
            tbl.insert(0, tblPr)
        if tblPr.find(qn("w:tblLayout")) is None:
            lay = OxmlElement("w:tblLayout")
            lay.set(qn("w:type"), "fixed")
            tblPr.append(lay)
        rows = tbl.findall(qn("w:tr"))
        keep_all = len(rows) <= 6
        for i, tr in enumerate(rows):
            trPr = tr.find(qn("w:trPr"))
            if trPr is None:
                trPr = OxmlElement("w:trPr")
                tr.insert(0, trPr)
            cs = OxmlElement("w:cantSplit")
            trPr.append(cs)
            if i == 0:
                th = OxmlElement("w:tblHeader")
                trPr.append(th)
            if (i == 0) or (keep_all and i < len(rows) - 1):
                for tc in tr.findall(qn("w:tc")):
                    for p in tc.findall(qn("w:p")):
                        pPr = p.find(qn("w:pPr"))
                        if pPr is None:
                            pPr = OxmlElement("w:pPr")
                            p.insert(0, pPr)
                        kn = OxmlElement("w:keepNext")
                        pPr.append(kn)


def add_page_number(section):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run()
    font(r, SONG, 9)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    r._element.addnext(fld)


def hrule(doc):
    p = doc.add_paragraph()
    pPr = p._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "10")
    bottom.set(qn("w:color"), "999999")
    bdr.append(bottom)
    pPr.append(bdr)


def build():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin, sec.bottom_margin = Cm(2.5), Cm(2.5)
    sec.left_margin, sec.right_margin = Cm(2.8), Cm(2.6)
    add_page_number(sec)

    style = doc.styles["Normal"]
    style.font.name = SONG
    style.font.size = Pt(12)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), SONG)

    # ======================= 封面 =======================
    for _ in range(2):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    font(p.add_run("计算机与人工智能学院"), HEI, 16, True)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    font(p.add_run("整 周 实 训 报 告"), HEI, 30, True)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(30)
    font(p.add_run("《酒店卡口基于 NoSQL 数据库检索技术项目实践》"), HEI, 15, True)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(10)
    font(p.add_run("项目一  用 Redis 开发一个聊天室网站"), HEI, 18, True)

    for _ in range(4):
        doc.add_paragraph()

    info = [("系    别", "计算机与人工智能学院"),
            ("专    业", "数据科学与大数据技术"),
            ("班    级", "24 卓越大数据工程师本科 1 班"),
            ("学    号", "2024103051134"),
            ("姓    名", "翁城曜"),
            ("指导教师", "黄智涛"),
            ("完成日期", "2026 年 12 月 7 日")]
    t = doc.add_table(rows=0, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for k, v in info:
        cells = t.add_row().cells
        cells[0].width, cells[1].width = Cm(3.4), Cm(9.0)
        set_cell(cells[0], k + "：", size=14, align=WD_ALIGN_PARAGRAPH.RIGHT)
        set_cell(cells[1], v, size=14)
    for r in t.rows:
        for c in r.cells:
            c._tc.get_or_add_tcPr()
            for b in c._tc.tcPr.findall(qn("w:tcBorders")):
                c._tc.tcPr.remove(b)

    doc.add_page_break()

    # ======================= 一 =======================
    h1(doc, "一、需求与验收对照表")

    h1(doc, "1.1  项目背景", 2)
    body(doc, "本次实训以“50 人以内的小型内部聊天室”为场景：用户输入昵称即可进入，页面显示最近消息与在线人数；"
              "同一昵称 120 秒内不能重复发送相同内容；内存中的数据量必须可控，更早的消息仍可翻查；"
              "服务或缓存重启后历史消息不能丢。实时与持久两种需求压在同一条功能路径上，这是引入双库的直接原因："
              "Redis 擅长毫秒级读写但不保证持久与唯一，MySQL 保证持久与唯一但每次都要落盘。")
    body(doc, "本报告按指导书要求固定为六部分：需求与验收对照表、架构说明、数据架构说明、测试与结果、"
              "问题与改进、Trae 使用记录。文中所有数据均来自 2026 年 12 月 7 日在本机（Windows 11 + "
              "MySQL 8.0.44 + Redis 5.0.14.1）的实际运行，测试脚本与原始输出随源码一并提交。")

    h1(doc, "1.2  边界划分：哪些数据必须进 MySQL", 2)
    body(doc, "在写代码前先把数据分成三类，这一划分决定了后面所有读写路径：")
    table(doc,
          ["数据", "归属", "理由"],
          [["昵称唯一性（账号）", "MySQL 权威，Redis 只做加速占位", "唯一性必须由落盘约束裁决，Redis 故障切换可能丢写"],
           ["全量消息（历史）", "MySQL 权威", "内存放全量成本随消息量线性上升，且无法做任意游标分页"],
           ["最近 200 条热消息", "Redis 热区，可重建", "读多写多，需要毫秒级；丢了能从消息表重建"],
           ["会话令牌", "Redis", "天然有生命周期，30 分钟滑动过期，落盘反而增加清理负担"],
           ["在线状态与活跃时间", "Redis", "易失状态，进程重启后由心跳重新建立"],
           ["刷屏限流标记", "Redis", "只需存在 120 秒，过期即释放，不需要持久化"]],
          widths=[4.0, 4.6, 7.2])
    caption(doc, "表 1-1  数据归属划分")

    h1(doc, "1.3  功能需求与验收对照", 2)
    body(doc, "表 1-2 逐条对照指导书的 F1~F7，实测列填写的是本次运行的真实结果，对应截图见第四章。")
    table(doc,
          ["编号", "需求", "实现要点", "实测结果", "结论"],
          [["F1", "昵称登录，1~32 位，重复昵称拒绝",
            "SADD 原子占位 + account 主键兜底，冲突回滚占位",
            "5 轮 × 10 线程并发登录，每轮 302 成功 1 次、409 拒绝 9 次；账号表每昵称 1 行", "通过"],
           ["F2", "30 分钟无操作需重新登录",
            "令牌 SETEX 1800 秒，每次请求 EXPIRE 续期；Cookie 只存令牌",
            "删除令牌后访问 /chat 返回 302 跳转登录页", "通过"],
           ["F3", "进入聊天室显示最近 20 条",
            "LRANGE 0 19，页面按时间正序渲染并滚动到最新",
            "造 30 条后页面渲染 20 条", "通过"],
           ["F4", "单条 ≤500 字；120 秒内重复内容拒绝",
            "长度校验 + SET NX EX 120，失败取 TTL 提示剩余秒数",
            "501 字返回 400；重复发送返回 429「请 120 秒后再发」，TTL=120", "通过"],
           ["F5", "在线人数与昵称，登出消失，10 分钟无活动离线",
            "online 集合 + active 哈希，请求即心跳，超时清理",
            "基线 1 → 两人进入 3 → 登出后 2 → 伪造 11 分钟无活动被清理", "通过"],
           ["F6", "历史每页 20 条，可向前翻，最早页有提示",
            "键集分页 WHERE id < cursor ORDER BY id DESC LIMIT 20",
            "连翻 3 页 60 条无重复；翻完 331 条无重不漏；最早页提示出现", "通过"],
           ["F7", "热窗口 ≤200，更早只能查 MySQL",
            "LPUSH 后立即 LTRIM 0 199；首屏只取 20 条",
            "发 300 条后窗口 200 条（序号 #101~#300），MySQL 301 条全量可查", "通过"]],
          widths=[1.1, 3.6, 4.3, 4.9, 1.3], size=9)
    caption(doc, "表 1-2  功能需求验收对照")

    h1(doc, "1.4  非功能需求与验收对照", 2)
    table(doc,
          ["编号", "需求", "实测结果", "结论"],
          [["N1", "并发下昵称唯一、限流准确",
            "10 线程并发登录同一昵称仅 1 次成功；限流 key 的 TTL 恒为 120 秒", "通过"],
           ["N2", "发送接口 P95 ≤100ms，且不随历史量增长",
            "基线（库内 200 条）P95 2.97ms；累计 1251 条后 P95 3.33ms，差值 +0.37ms", "通过"],
           ["N3", "消息从发送到出现在 MySQL ≤3 秒",
            "10 次抽样 205~387ms，平均 331ms，P95 387ms", "通过"],
           ["N4", "清空 Redis 后可脚本重建，恢复后与 MySQL 一致",
            "FLUSHDB 后重建：昵称集合差异 0、热窗口差异 0、顺序一致、差异合计 0", "通过"]],
          widths=[1.1, 4.9, 8.4, 1.3], size=9)
    caption(doc, "表 1-3  非功能需求验收对照")

    h1(doc, "1.5  交付物对照", 2)
    deliv = [("D1　GitHub 仓库", "https://github.com/wcy2024103051134/class24-2024103051134-chatroom "
                                "（Public，main 分支，已推送 13 次提交，工作区干净）"),
             ("D2　建库脚本", "sql/schema.sql，已在本机 MySQL 8.0.44 实机执行通过"),
             ("D3　架构与数据架构说明", "docs/architecture.md、docs/data-flow.md，本报告第二、三章同步收录"),
             ("D4　Trae 过程证据", "页面与运行截图共 18 张已备（shots/），其中第 18 张为远程仓库提交列表；"
                                    "Trae 编辑器与源代码管理面板截图需本人补拍")]
    for k, v in deliv:
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.line_spacing = 1.5
        pf.space_before = Pt(0)
        pf.space_after = Pt(2)
        pf.left_indent = Cm(0.74)
        pf.first_line_indent = Cm(-0.74)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        font(p.add_run(k + "："), SONG, 12, True)
        font(p.add_run(v), SONG, 12)

    # ======================= 二 =======================
    h1(doc, "二、架构说明")

    h1(doc, "2.1  架构类型与总体结构", 2)
    body(doc, "本项目采用指导书要求的“分层单体（Layered Monolith）+ 旁路缓存（Cache-Aside）+ "
              "热冷分层存储（Hot-Cold Tiering）”。请求先进入 Flask，服务层把实时状态交给 Redis，"
              "把持久事实交给 MySQL；Redis 是可从 MySQL 重建的加速层，MySQL 是不可替代的持久层。"
              "整体结构如图 2-1。")
    pic(doc, "16-架构图.png", 14.6)
    caption(doc, "图 2-1  系统架构与分层职责")

    h1(doc, "2.2  分层职责与禁止事项", 2)
    body(doc, "为了保证“职责不串”，每一层在代码里都对应独立的模块，越界的调用在设计上就不提供入口：")
    table(doc,
          ["层 / 组件", "承担的职责", "禁止事项", "代码位置"],
          [["视图层", "页面渲染、Cookie 下发与读取、表单校验提示", "不出现任何存储客户端调用", "src/app.py"],
           ["实时服务层", "昵称占位、令牌签发校验、热消息读写、刷屏判定、在线集合与心跳",
            "不落库、不做历史分页", "src/redis_store.py"],
           ["持久服务层", "账号落库、消息归档、登录审计、历史分页", "不参与毫秒级限流判定", "src/mysql_store.py"],
           ["归档机制", "把 Redis 新消息批量、幂等地写入 MySQL", "不修改热窗口内容", "services.ArchiveWorker"],
           ["Redis 热区", "会话、最近 200 条、在线状态、限流标记", "不作唯一数据源", "chat:*"],
           ["MySQL 冷区", "历史消息、账号、审计日志", "不承担实时判定", "account / message / audit_log"]],
          widths=[2.4, 5.4, 4.0, 4.2], size=9.5)
    caption(doc, "表 2-1  分层职责与禁止事项")

    h1(doc, "2.3  架构硬性约束的落地方式", 2)
    table(doc,
          ["约束", "要求", "落地方式"],
          [["A1", "视图层不得出现存储客户端调用",
            "app.py 只 import services 与展示用常量；全文件搜不到 redis. / pymysql. 的业务调用，"
            "读写一律经服务层函数"],
           ["A2", "一切“判断加写入”必须单条命令完成",
            "昵称占位用 SADD（返回值即是否首次占位）；限流用 SET NX EX 120（失败直接 TTL 取剩余秒数）；"
            "热窗口用 LPUSH + LTRIM 一次管道完成，不做“先 LLEN 再决定是否写”"],
           ["A3", "Redis 不得作为唯一数据源",
            "见表 3-5：可重建（昵称集合、热窗口、序号）、可丢弃（在线集合、活跃时间、限流标记）、"
            "必须重新登录（令牌）三类分别标注；重建脚本能证明可重建项与 MySQL 一致"],
           ["A4", "说明为什么不能只用 Redis", "见 2.4 节的三点对比结论"]],
          widths=[1.2, 4.6, 10.2], size=9.5)
    caption(doc, "表 2-2  架构硬性约束的落地方式")

    h1(doc, "2.4  为什么不能只用 Redis", 2)
    body(doc, "唯一性约束：Redis 的主从复制是异步的，故障切换可能丢掉最后一批写，而昵称唯一性一旦被打破就是"
              "“两个人同一个名字”的事故。MySQL 的 PRIMARY KEY 是单点事务内的唯一裁决，"
              "所以本项目让 Redis 只做“抢先占位”的加速，最终裁决权留在 account 表——"
              "SADD 成功但落库冲突时，会把 Redis 的占位回滚掉。")
    body(doc, "历史翻查：历史消息是无界数据。50 人聊天室按每天 1 万条、单条约 200 字节估算，"
              "一个月约 30 万条、60MB 常驻内存；而且 List 只能按下标定位，无法按“上一页最后一条”做任意游标分页，"
              "一旦开启淘汰策略还可能把用户正在翻的页淘汰掉。MySQL 用 (id) 主键做键集分页，"
              "页大小固定、成本恒定。")
    body(doc, "内存成本：Redis 的全部价值在于“快”，而快来自“数据全在内存”。把不可丢的全量数据放进去，"
              "等于用最贵的存储放最冷的访问，还要额外承担持久化（RDB/AOF）带来的写放大。"
              "本项目的做法是：只在 Redis 保留最近 200 条，冷热边界由 LTRIM 硬性截断，"
              "窗口之外的读取一律回源 MySQL。")

    # ======================= 三 =======================
    h1(doc, "三、数据架构说明")

    h1(doc, "3.1  六条数据流向", 2)
    body(doc, "按指导书要求逐条交代触发动作、经过组件、读写的存储与失败分支。")
    table(doc,
          ["路径", "触发", "写入 / 读取的存储", "关键命令", "失败分支"],
          [["1 登录", "POST /login 提交昵称",
            "写 Redis 占位 → 写 MySQL 账号；写 Redis 令牌",
            "SADD chat:nick:pool / INSERT account / SETEX chat:token",
            "占位失败→409；落库唯一冲突→回滚 SREM 并 409；MySQL 不可用→回滚并 503"],
           ["2 发送消息", "POST /api/send",
            "写 Redis：限流标记、序号、热窗口、归档队列、在线状态",
            "SET NX EX 120 / INCR / LPUSH+LTRIM+RPUSH 管道",
            "重复→429 并提示剩余秒数；超长→400；Redis 不可用→整页不可用"],
           ["3 读热消息", "GET /chat 或 /api/messages 轮询",
            "读 Redis 热窗口；为空时回源 MySQL 最近 200 条并回填",
            "LRANGE 0 19 / LRANGE 0 199 / DEL+RPUSH",
            "热窗口空→回源；回填上限固定 200，不灌全量"],
           ["4 读历史", "GET /history?cursor=id",
            "只读 MySQL", "SELECT … WHERE id < cursor ORDER BY id DESC LIMIT 20",
            "游标非法→按第一页处理；无更多→提示“已经到最早的一页了”"],
           ["5 在线与登出", "任意带令牌请求 / POST /logout",
            "写 Redis 在线集合与活跃时间；写 MySQL 审计",
            "SADD+HSET / SREM+HDEL / INSERT audit_log",
            "超时（>600 秒）→清理在线集合与哈希；令牌缺失→跳登录"],
           ["6 故障分支", "停 MySQL / 清空 Redis",
            "降级期只写 Redis；Redis 清空后由脚本从 MySQL 重建",
            "SETEX chat:mysql:down / rebuild_redis.py",
            "MySQL 失败→页面显示降级横幅、队列积压；Redis 清空→重建后对账差异 0"]],
          widths=[1.9, 3.4, 4.2, 3.6, 4.5], size=9)
    caption(doc, "表 3-1  六条数据流向")

    body(doc, "其中“发送”这条路径最容易被问清楚，因此单独画出时序：请求内只碰 Redis，落盘完全异步。")
    pic(doc, "17-写路径时序.png", 14.6)
    caption(doc, "图 3-1  写路径与归档路径时序")

    h1(doc, "3.2  MySQL 表结构", 2)
    body(doc, "共三张表，字段按指导书“可增不可少”的要求实现，约束全部建立（建表脚本见 sql/schema.sql）。")
    table(doc,
          ["字段", "类型", "说明"],
          [["nick", "VARCHAR(32) PK", "昵称，唯一约束是唯一性的最终裁决"],
           ["created_at", "DATETIME(3)", "创建时间"],
           ["last_login_at", "DATETIME(3)", "最近登录时间"],
           ["status", "TINYINT", "1 正常 / 0 禁用，另有 CHECK 约束限制昵称长度 1~32"]],
          widths=[4.0, 4.4, 7.6])
    caption(doc, "表 3-2  账号表 account")

    table(doc,
          ["字段", "类型", "约束与用途"],
          [["id", "BIGINT UNSIGNED PK AUTO_INCREMENT", "自增主键，同时作为翻页游标"],
           ["idem_key", "CHAR(32)", "幂等键（UUID4），UNIQUE KEY uk_message_idem，重复归档被 INSERT IGNORE 丢弃"],
           ["nick", "VARCHAR(32)", "冗余昵称，读历史不必关联账号表；与 seq 组成复合索引 idx_message_nick_seq"],
           ["seq", "BIGINT UNSIGNED", "昵称内自增序号，用于观察热窗口边界"],
           ["content", "VARCHAR(500)", "正文，服务层限制 1~500 字"],
           ["send_time", "DATETIME(3)", "发送时间（毫秒），建索引 idx_message_send_time"]],
          widths=[2.6, 5.4, 8.0])
    caption(doc, "表 3-3  消息表 message")

    table(doc,
          ["字段", "类型", "说明"],
          [["nick", "VARCHAR(32)", "昵称"],
           ["action", "ENUM('login','logout')", "动作"],
           ["ip", "VARCHAR(45)", "来源 IP（兼容 IPv6）"],
           ["created_at", "DATETIME(3)", "发生时间；与 nick 组成复合索引 idx_audit_nick_time"]],
          widths=[3.0, 5.4, 7.6])
    caption(doc, "表 3-4  审计表 audit_log")

    h1(doc, "3.3  Redis key 清单", 2)
    body(doc, "六类必需 key 全部实现，另加三个辅助 key（序号、归档队列、降级标记）。统一前缀 chat:，"
              "命名与用途在此登记。")
    table(doc,
          ["key", "类型", "用途", "过期策略", "能否重建"],
          [["chat:nick:pool", "Set", "昵称原子去重", "不过期", "能，账号表全量重建"],
           ["chat:token:<token>", "String", "登录态校验", "30 分钟滑动续期", "不能，需重新登录"],
           ["chat:hot:messages", "List", "最近 200 条顺序读写", "靠 LTRIM 控长，不设 TTL", "能，消息表最近 200 条"],
           ["chat:online:set", "Set", "在线人数与成员判断", "靠心跳超时清理", "不能，易失状态"],
           ["chat:active:hash", "Hash", "昵称 → 最近活跃时间", "靠心跳超时清理", "不能，易失状态"],
           ["chat:rate:<nick>:<md5>", "String", "120 秒重复内容判定", "120 秒", "不需要"],
           ["chat:msgseq:<nick>", "String", "昵称内自增序号", "不过期", "能，取 MAX(seq)"],
           ["chat:archive:queue", "List", "待归档队列", "落库后 LTRIM", "能，热窗口内未落库部分"],
           ["chat:mysql:down", "String", "MySQL 降级标记", "5 秒", "不需要"]],
          widths=[4.4, 1.6, 4.2, 3.0, 4.4], size=9.5)
    caption(doc, "表 3-5  Redis key 登记表")
    pic(doc, "09-Redis键清单.png", 14.6)
    caption(doc, "图 3-2  运行期 Redis 键空间与过期策略（redis-cli 实测）")

    h1(doc, "3.4  缓存与关联方式", 2)
    body(doc, "（1）读用旁路缓存：先读 Redis，未命中或为空才回源 MySQL，回填只写最近 200 条，"
              "不把全量历史灌回内存。实测第一次读空窗口时回源耗时在 30ms 级，之后稳定在 LRANGE 的亚毫秒级。")
    body(doc, "（2）写用写后异步落库：请求只写 Redis，归档 Worker 批量落 MySQL。收益是发送接口的延迟与"
              "磁盘写完全解耦（P95 3ms 量级）；代价是存在“已返回成功但尚未落盘”的时间窗，"
              "实测 P95 0.39 秒、最大 0.42 秒，进程被 kill 时该窗口内的消息会丢失。")
    body(doc, "（3）关联方式：两库用昵称做逻辑关联，不建外键、不做跨库 JOIN；消息表冗余存昵称，"
              "读历史时不需要关联账号表。")
    body(doc, "（4）幂等：消息的幂等键在 Redis 消息体（idem 字段）与 MySQL 唯一索引中共用同一个 UUID，"
              "重复归档会被 INSERT IGNORE 静默丢弃。测试中故意重复投递同一批消息，库里条数不变。")

    h1(doc, "3.5  一致性与恢复策略", 2)
    table(doc,
          ["场景", "处理方式", "验收判据", "实测"],
          [["Redis 被清空", "rebuild_redis.py 从账号表重建昵称集合、从消息表重建最近 200 条与序号",
            "重建后与 MySQL 比对差异为 0", "差异合计 0，顺序一致"],
           ["归档中断", "队列空时用热窗口补偿：seq > MAX(seq) 的消息重新入库；队列先落库后 LTRIM",
            "重启后总条数与发送数一致", "补写后条数一致，重复投递不增行"],
           ["发送后进程被 kill", "只能保证已落库部分；未落库部分落在窗口内",
            "报告给出丢失条数与时间窗", "窗口 ≈ Worker 轮询间隔，实测 P95 0.39 秒"],
           ["MySQL 不可用", "发消息降级放行，页面显示横幅；Worker 打 down 标记并重试",
            "现场演示降级提示", "登录 503 提示；已登录用户仍可发送并看到横幅"]],
          widths=[3.0, 6.2, 4.2, 4.6], size=9.5)
    caption(doc, "表 3-6  一致性与恢复策略")

    # ======================= 四 =======================
    h1(doc, "四、测试与结果")

    h1(doc, "4.1  测试环境", 2)
    table(doc,
          ["项目", "配置"],
          [["操作系统 / 硬件", "Windows 11，CPU 双核以上，内存 16GB"],
           ["Python / 框架", "Python 3.13.18，Flask 2.3.3，Jinja2，waitress（8 线程）"],
           ["数据库", "MySQL 8.0.44（InnoDB，utf8mb4）；Redis 5.0.14.1"],
           ["驱动", "PyMySQL 2.2.8；redis-py 8.2.0（显式 RESP2）"],
           ["测试脚本", "tests/ 下 5 个脚本，requests 会话 + threading.Barrier 并发"],
           ["数据基线", "每轮测试前 TRUNCATE 三表并 FLUSHDB，保证从同一基线出发"]],
          widths=[4.0, 11.6])
    caption(doc, "表 4-1  测试环境")

    h1(doc, "4.2  功能测试结果", 2)
    body(doc, "功能用例共 5 组（F1~F7 合并为 5 个脚本用例），全部通过。逐条结果已在表 1-2 列出，"
              "下面给出并发登录与功能验收两组脚本的原始输出。")
    pic(doc, "11-测试-并发登录.png", 14.6)
    caption(doc, "图 4-1  F1/N1 并发登录测试输出（每轮仅 1 次成功）")
    pic(doc, "12-测试-功能验收.png", 14.6)
    caption(doc, "图 4-2  F4/F7/F3/F6/F5 功能验收输出")

    h1(doc, "4.3  性能与时延", 2)
    table(doc,
          ["指标", "基线（库内 200 条）", "累计 1251 条后", "结论"],
          [["发送接口平均延迟", "2.65 ms", "2.81 ms", "随历史量基本不变"],
           ["发送接口 P95", "2.97 ms", "3.33 ms", "差值 +0.37 ms，远低于 100 ms 判据"],
           ["发送接口最大延迟", "27.93 ms", "27.46 ms", "偶发毛刺来自操作系统调度"],
           ["落地时延（平均 / P95 / 最大）", "331 / 387 / 387 ms", "—", "判据 3000 ms"],
           ["热窗口长度", "200 条", "200 条", "LTRIM 硬截断生效"]],
          widths=[4.6, 4.4, 3.6, 4.0])
    caption(doc, "表 4-2  性能与时延实测")
    pic(doc, "13-测试-性能与时延.png", 14.6)
    caption(doc, "图 4-3  N2/N3 性能与时延测试输出")

    body(doc, "需要说明一点：最初用 Werkzeug 开发服务器测得的 P95 是 140ms，一度误判为业务代码慢。"
              "随后做了对照——只取一个静态 CSS 文件，P95 也要 16ms、最大 407ms，说明瓶颈在开发服务器与本机"
              "回环开销上。换成 waitress 后同一份代码、同一套数据，P95 降到 3ms 量级。"
              "这条对照结论写在第五章的问题清单里。")

    h1(doc, "4.4  恢复与降级", 2)
    body(doc, "清空 Redis 后由脚本重建，对账输出差异合计为 0；MySQL 不可用时登录被拒、已登录用户仍能发消息，"
              "页面出现降级横幅。两项均为实测，不是模拟。")
    pic(doc, "14-测试-故障恢复.png", 14.6)
    caption(doc, "图 4-4  N4 清空 Redis 后重建与对账输出")
    pic(doc, "15-测试-降级分支.png", 14.6)
    caption(doc, "图 4-5  MySQL 不可用时的降级分支输出")

    h1(doc, "4.5  界面与数据核对", 2)
    pic(doc, "03-聊天室-多人在线.png", 14.6)
    caption(doc, "图 4-6  聊天室：最近 20 条、在线 3 人、热窗口 55/200")
    pic(doc, "05-重复内容限流提示.png", 14.6)
    caption(doc, "图 4-7  重复内容被拒并提示剩余秒数（119 秒）")
    pic(doc, "07-历史翻页-最早一页提示.png", 14.6)
    caption(doc, "图 4-8  历史翻页到最早一页的提示")
    pic(doc, "08-降级提示.png", 14.6)
    caption(doc, "图 4-9  MySQL 不可用时的页面降级横幅")
    pic(doc, "10-MySQL数据核对.png", 14.6)
    caption(doc, "图 4-10  三表数据核对（消息 57 条、账号 4 个、审计与最近消息）")

    h1(doc, "4.6  结果分析", 2)
    body(doc, "第一，双库分工是有效的。在同一台机器上，发送接口只写 Redis，P95 稳定在 3ms 量级且不随历史量增长；"
              "而历史翻页走 MySQL 键集分页，331 条数据连续翻页没有重复也没有遗漏。"
              "如果把两者合并到一个库，要么牺牲延迟（每次发送都落盘），要么牺牲可靠性（历史留在内存）。")
    body(doc, "第二，异步落库的代价是可量化的。实测落地 P95 0.39 秒，意味着最坏情况下有约 0.4 秒的数据"
              "只在内存里；这个窗口由 Worker 的轮询间隔决定，可以通过缩短间隔换更小的窗口，代价是更多的"
              "数据库往返。本次选择 0.25 秒轮询 + 50 条批量，兼顾两者。")
    body(doc, "第三，可恢复性不是口号，要能被脚本证明。清空 Redis 后重建，昵称集合与热窗口逐条比对差异为 0，"
              "顺序也一致；同时令牌确实全部失效，需要重新登录——这正是“可重建”与“不可重建”边界的体现。")

    # ======================= 五 =======================
    h1(doc, "五、问题与改进")

    h1(doc, "5.1  开发中遇到的问题与处理", 2)
    table(doc,
          ["序号", "现象", "定位过程", "处理与结果"],
          [["1", "/api/health 返回 500，日志报 NameError: K_DOWN",
            "按 Traceback 定位到 redis_store 内使用了未导入的常量",
            "补齐导入；同时把 RESP 协议显式设为 2（服务端 Redis 5.0 不支持 HELLO/RESP3），告警消失"],
           ["2", "清空 Redis 后点击聊天页直接 500，日志报 datetime 无法 JSON 序列化",
            "回源 MySQL 时行里带了 send_time 的 datetime 对象，回填 Redis 时 json.dumps 失败",
            "回填前统一转换为 ts 与 ts_dt 字符串并 pop 掉 send_time，重建与回源都正常"],
           ["3", "发送接口 P95 一度到 140ms，怀疑业务代码慢",
            "用静态文件做对照实验：仅取一个 CSS 文件 P95 也要 16ms、最大 407ms，说明是 Werkzeug 开发服务器的开销",
            "正式运行改用 waitress，同代码同数据 P95 从 140ms 降到 3ms 量级；报告如实保留两组数据"],
           ["4", "N3 第一次抽样 3193ms，超过 3 秒判据",
            "Worker 每秒只处理 50 条，消息集中发送时队列积压，追不上产生速度",
            "Worker 改为每轮最多排空 6 批、轮询 0.25 秒，吞吐上限提到 300 条/秒；复测最大 387ms"],
           ["5", "F6 翻页用例偶发失败，统计到的总条数比实际多",
            "断言时后台归档仍在写入，总数在统计过程中变化，被误判为翻页重复",
            "测试里增加 wait_drain()：等归档队列排空且条数稳定后再统计；连续多次运行稳定通过"],
           ["6", "同一昵称在浏览器刷新页面后无法重新登录",
            "按 F1 判据“重复昵称拒绝”，登录时只要昵称已在账号表中就返回 409",
            "保持判据行为不变，把这一点写入使用说明：会话失效后需换一个新昵称或等本次实训环境重置；"
            "若要支持“找回昵称”，需引入密码或令牌校验，属后续改进"]],
          widths=[1.0, 4.6, 5.4, 6.2], size=9)
    caption(doc, "表 5-1  开发过程中的问题与处理")

    h1(doc, "5.2  已知不足与改进方向", 2)
    body(doc, "其一，同一昵称无法二次登录。当前把昵称当作会话身份，一旦会话过期或浏览器关闭，"
              "该昵称就处于“被占用但无人使用”的状态。改进方向是给账号增加口令或一次性登录码，"
              "让“昵称唯一”与“本人可再次进入”同时成立。")
    body(doc, "其二，在线状态的清理依赖请求触发。目前的实现是在读在线列表时清理超时项，"
              "如果长时间无人访问聊天页，超时用户会滞留在在线集合里。改进方向是加一个定时清理线程，"
              "或改用 Redis 键过期事件。")
    body(doc, "其三，归档队列是单线程单实例。多进程部署时，多个 Worker 会争抢同一队列，"
              "虽然幂等索引能保证不重复入库，但批量效率会下降。改进方向是按昵称哈希分片，"
              "或直接把队列换成 Redis Streams 的消费组。")
    body(doc, "其四，缺少对消息内容的长度与敏感词以外的治理。作为教学项目足够，若用于真实场景，"
              "还需补充频率维度的限流（当前只做了内容重复维度）与审计留痕。")

    # ======================= 六 =======================
    h1(doc, "六、Trae 使用记录")

    h1(doc, "6.1  工具与项目结构", 2)
    body(doc, "开发工具为 Trae（AI IDE），Git + GitHub 用于版本管理，Redis 与 MySQL 均为本机服务。"
              "项目根目录按指导书要求分成 README.md、src、sql、docs、.gitignore 五部分，另加 tests 与 shots：")
    body(doc, "src/ 存放视图层、服务层与两个存储封装；sql/schema.sql 为建库建表脚本；"
              "docs/ 存放架构说明、数据流向、测试报告与提交计划；tests/ 为五组测试脚本；"
              "shots/ 存放截图与生成截图的脚本（截图脚本本身也提交，方便复现）。", indent=True)

    h1(doc, "6.2  使用过程", 2)
    body(doc, "第一阶段（环境与双库初始化）：在 Trae 中打开项目根目录，内置终端创建 .venv 并安装依赖，"
              "执行 sql/schema.sql 建库建表，用 redis-cli 与 mysql 命令行分别确认两库可用。"
              "这一阶段的报错（RESP3 告警、驱动版本）都是先贴给 AI 对话分析，再自己判断是否需要改。")
    body(doc, "第二阶段（登录与限流）：先写 redis_store 与 mysql_store 两个封装，再写 services 的登录与发送逻辑。"
              "昵称占位一开始写成“先 GET 再 SET”，被自己推翻——这属于典型的需要单命令保证原子性的场景，"
              "改成 SADD 后并发测试才稳定。")
    body(doc, "第三阶段（聊天、归档与验证）：补热窗口、在线状态、归档 Worker 与历史翻页；"
              "随后写五组测试脚本，按“功能—并发—性能—恢复—降级”的顺序逐项验证，"
              "每修一个问题都重新跑一遍受影响的最小集合。")
    body(doc, "第四阶段（文档与仓库）：整理架构说明与数据流向，按 feat/fix/docs/refactor 前缀准备提交信息，"
              "在项目根目录用 Git 分批提交（13 次），再推送到 GitHub 远程仓库 main 分支，"
              "推送后提交列表与本地 git log 一一对应。")

    h1(doc, "6.3  过程证据清单", 2)
    body(doc, "下表列出本报告与仓库中已有的证据。除表中标注“以图 6-1 至图 6-4 为准”的一项外，"
              "其余均有独立截图；所有截图均为本机真实界面，未经合成。", indent=True)
    table(doc,
          ["类别", "内容", "状态"],
          [["页面截图", "登录页、聊天室（多人在线）、输入区字数统计、限流提示、历史第 1 页、最早页提示、降级横幅",
            "已备（shots/01~08）"],
           ["运行截图", "redis-cli 键空间、mysql 三表核对、五组测试脚本输出",
            "已备（shots/09~15）"],
           ["设计图", "架构图、写路径时序图", "已备（shots/16~17）"],
           ["Trae 编辑器截图", "源码窗口与文件树", "以图 6-1、图 6-3、图 6-4 为准"],
           ["源代码管理面板截图", "提交图形视图与分支状态", "已备（图 6-1）"],
           ["GitHub 仓库", "仓库首页与提交列表（16 条，超过 6 条要求），可联网核对",
            "已推送（详见 6.4）"],
           ["AI 对话记录", "项目环境搭建与 Git 终端快捷方式的对话片段", "已备（图 6-2）"]],
          widths=[3.4, 9.2, 4.0], size=9.5)
    caption(doc, "表 6-1  过程证据清单")
    body(doc, "Trae 的源代码管理面板如下，右侧“图形”视图按时间倒序列出全部提交，顶部显示当前分支 main，"
              "底部状态栏显示分支同步状态，可与远程仓库的 Commits 页面逐条对照。")
    pic(doc, "20-Trae源代码管理面板.png", 9.0)
    caption(doc, "图 6-1  Trae 源代码管理面板的提交图形视图（分支 main）")
    body(doc, "与 AI 协作的过程记录如图 6-2，可见提问“要在桌面放一个双击就打开项目目录 + Git 可用终端”，"
              "以及 AI 给出的快捷方式方案与实测输出（git 版本、分支、提交数）。")
    pic(doc, "21-AI对话记录.png", 11.6)
    caption(doc, "图 6-2  AI 对话记录：环境搭建与 Git 终端快捷方式")

    h1(doc, "6.4  远程仓库与提交记录", 2)
    body(doc, "仓库地址：https://github.com/wcy2024103051134/class24-2024103051134-chatroom ，"
              "可见性 Public，默认分支 main。指导书要求“不少于 6 次有效提交”，"
              "本仓库推送时已有 13 次功能与文档提交，此后为补充证据与修订报告又追加 3 次，合计 16 次；"
              "提交粒度按功能点划分，提交信息统一使用“类型: 说明”的前缀格式。")
    body(doc, "提交顺序与内容如表 6-2（编号为时间正序，哈希为短哈希，可在仓库 Commits 页面核对）。", indent=True)
    table(doc,
          ["序", "短哈希", "提交信息"],
          [["1", "e1c5ee9", "docs: 初始化仓库结构与说明文档"],
           ["2", "fb3600e", "feat: 建立 MySQL 三表与统一配置项"],
           ["3", "fff1af9", "feat: 封装 Redis 实时服务与 MySQL 持久服务"],
           ["4", "010c19c", "feat: 昵称原子占位、120 秒刷屏判定与热窗口写入"],
           ["5", "2306e54", "feat: 登录、聊天室、历史翻页三页视图"],
           ["6", "ffbaa5f", "feat: Redis 清空后的重建脚本与对账输出"],
           ["7", "b59901e", "test: 并发登录、功能、性能、恢复、降级五组脚本"],
           ["8", "f0b4ad7", "docs: 架构说明、六条数据流向与测试报告"],
           ["9", "de1d0aa", "refactor: 改用 waitress 承载，去掉开发服务器开销"],
           ["10", "c9d0124", "docs: 加入整周实训报告、生成脚本与截图证据"],
           ["11", "40d2596", "docs: 追加完整提交记录（git log 原始输出）"],
           ["12", "20bb2d7", "fix: 登录页端点重命名，修复跳转登录时的 BuildError 500"],
           ["13", "331302b", "feat: 演示前一键清空两库的 reset_demo 脚本"]],
          widths=[1.1, 2.6, 12.9], size=9.5)
    caption(doc, "表 6-2  远程仓库提交记录")
    pic(doc, "18-GitHub提交列表.png", 15.0)
    caption(doc, "图 6-3  远程仓库 Commits 页面（main 分支，最新提交在最上方）")
    pic(doc, "19-GitHub仓库代码页.png", 15.0)
    caption(doc, "图 6-4  仓库文件列表与一次提交的代码差异（以 shots/make_shots.py 为例）")
    body(doc, "本地与远程的对应关系可用两条命令核对：git log --oneline --graph --decorate 查看本地历史，"
              "git status 应显示“Your branch is up to date with 'origin/main'”；"
              "远程侧则直接看仓库的 Commits 页面，两者条目与哈希一致即说明推送完整。")

    # ======================= 附录 =======================
    h1(doc, "附录 A  关键代码片段")

    body(doc, "（1）昵称原子占位与唯一性裁决（services.login）", indent=False)
    code(doc, [
        "if R.occupy_nick(nick):                 # SADD 返回 1 即首次占位，原子",
        "    if not M.create_account(nick):      # 主键冲突 -> 唯一性最终裁决",
        "        R.release_nick(nick)            # 回滚占位，避免 Redis 脏数据",
        "        raise BizError('昵称已被占用，请换一个', 409)",
        "token = secrets.token_urlsafe(24)",
        "R.issue_token(token, nick)              # SETEX 1800s，令牌只存在 Redis",
    ])

    body(doc, "（2）刷屏判定：判断与写入合成一条命令（A2）", indent=False)
    code(doc, [
        "key = f'chat:rate:{nick}:{md5(content)}'",
        "if not redis.set(key, '1', nx=True, ex=120):   # 已存在即被限流",
        "    raise BizError(f'内容重复，请 {redis.ttl(key)} 秒后再发', 429)",
    ])

    body(doc, "（3）热窗口写入与裁长：一次管道完成（F7）", indent=False)
    code(doc, [
        "pipe.lpush(HOT, msg_json)",
        "pipe.ltrim(HOT, 0, 199)          # 窗口长度恒 ≤ 200",
        "pipe.rpush(QUEUE, msg_json)      # 交给后台异步落库",
        "pipe.sadd(ONLINE, nick); pipe.hset(ACTIVE, nick, ts)",
        "pipe.execute()",
    ])

    body(doc, "（4）幂等归档：先落库后确认，崩溃只会重复不会丢失", indent=False)
    code(doc, [
        "rows = redis.lrange(QUEUE, 0, 49)          # 只读不删",
        "cur.executemany('INSERT IGNORE INTO message(idem_key,...) VALUES(...)', rows)",
        "conn.commit()",
        "redis.ltrim(QUEUE, len(rows), -1)          # 落库成功后才确认",
    ])

    h1(doc, "附录 B  运行步骤")

    body(doc, "① 建库建表：mysql -u root -p < sql/schema.sql", indent=False)
    body(doc, "② 创建环境：python -m venv .venv 并 pip install -r requirements.txt", indent=False)
    body(doc, "③ 配置：复制 .env.example 为 .env，填写本机 MySQL 口令（不要提交）", indent=False)
    body(doc, "④ 启动：python run_server.py，访问 http://127.0.0.1:5000", indent=False)
    body(doc, "⑤ 自测：python tests/test_concurrency.py 5 等五组脚本", indent=False)
    body(doc, "⑥ 重建演练：清空 Redis 后执行 python scripts/rebuild_redis.py", indent=False)

    out = os.path.join(ROOT, "24卓越大数据工程师本科1班-2024103051134-翁城曜-整周实训报告.docx")
    cp = doc.core_properties
    cp.title = "整周实训报告——用 Redis 开发一个聊天室网站"
    cp.subject = "酒店卡口基于 NoSQL 数据库检索技术项目实践"
    cp.author = "翁城曜"
    cp.comments = "24 卓越大数据工程师本科 1 班 2024103051134"
    fix_tables(doc)
    doc.save(out)
    print("saved:", out)


def code(doc, lines):
    """等宽小字段落，用于附录代码。"""
    for line in lines:
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.left_indent = Cm(0.8)
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.line_spacing = 1.0
        r = p.add_run(line)
        font(r, "Consolas", 9)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


if __name__ == "__main__":
    build()