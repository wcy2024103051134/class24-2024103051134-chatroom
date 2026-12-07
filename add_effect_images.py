"""把整周实训报告中的运行效果截图插入到实验报告表单的“实施效果”栏。

用法：python add_effect_images.py <整周实训报告.docx> <表单.docx> <输出.docx>
"""

import os
import re
import sys
import tempfile

import docx
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

# 选用哪些图（按整周报告中的图题关键字匹配）及在图下显示的文字
PICK = [
    ("图 4-6", "图 1  聊天室界面：最近 20 条、在线 3 人、热窗口 55/200"),
    ("图 4-7", "图 2  同一昵称重复发送被拒，提示剩余 119 秒"),
    ("图 4-8", "图 3  历史翻页到最早一页的明确提示"),
    ("图 4-9", "图 4  MySQL 不可用时页面顶部的降级横幅"),
    ("图 4-1", "图 5  F1/N1 并发登录：每轮 10 次仅 1 次成功"),
    ("图 4-2", "图 6  F3~F7 功能验收输出（全部 PASS）"),
    ("图 4-3", "图 7  N2/N3 发送接口 P95 与落地时延"),
    ("图 4-4", "图 8  N4 清空 Redis 后重建与对账（差异 0）"),
    ("图 4-5", "图 9  MySQL 不可用时的接口降级分支"),
    ("图 4-10", "图 10  三表数据核对（消息、账号、审计日志）"),
    ("图 3-2", "图 11  运行期 Redis 键空间与过期策略"),
]

INTRO = ("本项目在真实运行环境下取得的实施效果如下：功能需求 F1~F7、非功能需求 N1~N4 "
         "全部达到验收判据，两库数据一致，故障场景均有降级与恢复表现。以下截图均为本机实录，未经合成。")

CAPTION_STYLE = dict(size=Pt(9), name="宋体")


def collect_images(src):
    """按出现顺序返回 [(图题编号, 图片blob)]"""
    d = docx.Document(src)
    out = []
    pending = None
    for p in d.paragraphs:
        blips = p._p.findall(
            './/{http://schemas.openxmlformats.org/drawingml/2006/main}blip')
        if blips:
            pending = blips[0].get(qn("r:embed"))
            continue
        t = p.text.strip()
        if t.startswith("图 ") and pending:
            rid = pending
            blob = d.part.related_parts[rid].blob
            m = re.match(r'图\s*(\d+-\d+)', t)
            key = f'图 {m.group(1)}' if m else t[:8]
            out.append((key, blob, t))
            pending = None
    return out


def add_caption(cell, text):
    p = cell.paragraphs[-1] if cell.paragraphs else cell.add_paragraph()
    if p.text.strip():
        p = cell.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(text)
    r.font.size = CAPTION_STYLE["size"]
    r.font.name = CAPTION_STYLE["name"]
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")


def main(src, form, dst):
    imgs = collect_images(src)
    by_key = {}
    for key, blob, cap in imgs:
        by_key.setdefault(key.strip(), blob)
    chosen = []
    for key, label in PICK:
        blob = by_key.get(key)
        if blob is None:
            print("未找到", key)
            continue
        chosen.append((blob, label))
    print("选用图片", len(chosen))

    tmpdir = os.path.join(tempfile.gettempdir(), "form_shots")
    os.makedirs(tmpdir, exist_ok=True)
    paths = []
    for i, (blob, label) in enumerate(chosen, 1):
        fp = os.path.join(tmpdir, f"shot{i:02d}.png")
        with open(fp, "wb") as f:
            f.write(blob)
        paths.append((fp, label))

    d = docx.Document(form)
    cell = d.tables[1].rows[1].cells[1]  # 实施效果

    # 清掉单元格里的空段落，写引导语
    for p in list(cell.paragraphs):
        p._element.getparent().remove(p._element)
    p = cell.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.15
    r = p.add_run(INTRO)
    r.font.size = Pt(10.5)
    r.font.name = "宋体"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    rows = (len(paths) + 1) // 2
    tbl = cell.add_table(rows=rows, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    for row in tbl.rows:
        for c in row.cells:
            c.width = Cm(6.0)

    for idx, (fp, label) in enumerate(paths):
        c = tbl.rows[idx // 2].cells[idx % 2]
        # 清空默认空段
        for p in list(c.paragraphs):
            p._element.getparent().remove(p._element)
        c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
        pic_p = c.add_paragraph()
        pic_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pic_p.paragraph_format.space_before = Pt(2)
        pic_p.paragraph_format.space_after = Pt(0)
        pic_p.add_run().add_picture(fp, width=Cm(5.6))
        add_caption(c, label)

    d.save(dst)
    print("saved", dst)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])