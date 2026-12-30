from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR

OUT = "DesertGold_Planning_Pages3-4.pptx"

BG = RGBColor(0xF7, 0xF3, 0xEA)
WHITE = RGBColor(0xFF, 0xFD, 0xF8)
INK = RGBColor(0x17, 0x3E, 0x35)
MUTED = RGBColor(0x6D, 0x78, 0x71)
ACCENT = RGBColor(0xC6, 0x8B, 0x3C)
ACCENT_DARK = RGBColor(0x9C, 0x6B, 0x2C)
TEAL = RGBColor(0x2F, 0x7D, 0x6D)
SAND = RGBColor(0xEA, 0xDF, 0xCB)
PALE_TEAL = RGBColor(0xE3, 0xEF, 0xEB)
PALE_ACCENT = RGBColor(0xF4, 0xE8, 0xD4)
LIGHT_LINE = RGBColor(0xDF, 0xD5, 0xC5)
FONT = "PingFang SC"
FONT_NUM = "Arial"

# Final numbers: DP from Jiang Bowen's uploaded README; Joint from local run
# on the same 3,300 confirm seeds.
JOINT_MEAN = "5,846.33"
JOINT_DEATH = "16.76%"
JOINT_MINE = "88.97%"
JOINT_GOLD = "76.33%"

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)


def set_bg(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_text(slide, text, x, y, w, h, *, size=16, color=INK, bold=False,
             font=FONT, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP,
             line_spacing=1.0, space_after=0, italic=False):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = valign
    lines = str(text).split("\n")
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after)
        run = p.add_run()
        run.text = line
        run.font.name = font
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = color
    return box


def add_bullets(slide, items, x, y, w, h, *, size=14, color=INK,
                bullet=ACCENT, gap=5, line_spacing=1.08):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.line_spacing = line_spacing
        p.space_after = Pt(gap)
        r1 = p.add_run()
        r1.text = "•  "
        r1.font.name = FONT
        r1.font.size = Pt(size)
        r1.font.color.rgb = bullet
        r2 = p.add_run()
        r2.text = item
        r2.font.name = FONT
        r2.font.size = Pt(size)
        r2.font.color.rgb = color
    return box


def add_card(slide, x, y, w, h, *, fill=WHITE, line=LIGHT_LINE,
             radius=0.06, line_width=0.8, accent=None):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,
                                 Inches(x), Inches(y), Inches(w), Inches(h))
    try:
        shp.adjustments[0] = radius
    except Exception:
        pass
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(line_width)
    shp.shadow.inherit = False
    if accent is not None:
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,
                                     Inches(x + 0.08), Inches(y + 0.20),
                                     Inches(0.06), Inches(h - 0.40))
        bar.fill.solid()
        bar.fill.fore_color.rgb = accent
        bar.line.fill.background()
        bar.shadow.inherit = False
    return shp


def add_chip(slide, text, x, y, w, h, *, fill=PALE_ACCENT, color=ACCENT_DARK,
             size=10.5, bold=True, line=None, font=FONT):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,
                                 Inches(x), Inches(y), Inches(w), Inches(h))
    try:
        shp.adjustments[0] = 0.25
    except Exception:
        pass
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(0.7)
    shp.shadow.inherit = False
    tf = shp.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = text
    r.font.name = font
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color
    return shp


def add_header(slide, kicker, title):
    add_text(slide, kicker, 0.74, 0.34, 8.8, 0.26, size=10.5, color=ACCENT,
             bold=True, font=FONT)
    add_text(slide, title, 0.74, 0.62, 11.9, 0.74, size=27, color=INK,
             bold=True, font=FONT, line_spacing=1.0)
    ln = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,
                                    Inches(0.74), Inches(1.45),
                                    Inches(12.58), Inches(1.45))
    ln.line.color.rgb = LIGHT_LINE
    ln.line.width = Pt(0.8)


def add_footer(slide, num, total=4):
    add_text(slide, "DesertGold  ·  Planning 模块", 0.74, 7.12, 5.0, 0.22,
             size=8.5, color=MUTED, font=FONT)
    add_text(slide, f"{num:02d} / {total:02d}", 11.86, 7.12, 0.72, 0.22,
             size=8.5, color=MUTED, font=FONT_NUM, align=PP_ALIGN.RIGHT)


def add_table(slide, data, x, y, w, h, *, col_widths, font_size=11.5,
              row_fills=None, text_colors=None, bold_cells=None,
              left_cols=(0,)):
    rows, cols = len(data), len(data[0])
    shape = slide.shapes.add_table(rows, cols, Inches(x), Inches(y),
                                   Inches(w), Inches(h))
    table = shape.table
    table.first_row = True
    table.horz_banding = False
    for i, cw in enumerate(col_widths):
        table.columns[i].width = Inches(cw)
    for r in range(rows):
        for c in range(cols):
            cell = table.cell(r, c)
            cell.margin_left = cell.margin_right = Inches(0.07)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.word_wrap = True
            lines = str(data[r][c]).split("\n")
            tf.clear()
            for i, line in enumerate(lines):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                p.alignment = PP_ALIGN.LEFT if c in left_cols else PP_ALIGN.CENTER
                run = p.add_run()
                run.text = line
                run.font.name = FONT
                run.font.size = Pt(font_size)
                if r == 0:
                    run.font.bold = True
                    run.font.color.rgb = WHITE
                else:
                    run.font.color.rgb = (text_colors or {}).get((r, c), INK)
                    if bold_cells and (r, c) in bold_cells:
                        run.font.bold = True
            cell.fill.solid()
            cell.fill.fore_color.rgb = row_fills[r] if row_fills else (
                INK if r == 0 else WHITE)
    for r in range(rows):
        table.rows[r].height = Inches(h / rows)
    return shape


def set_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


# ---------- slide 1: method + iteration ----------
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide, BG)
add_header(slide, "03 / 规划线 · 方法与迭代",
           "规划方法：从矿上采样，走到开局联合规划")

card_y = 1.66
card_h = 2.98
xs = (0.74, 4.75, 8.76)
card_w = 3.82

# 01 weather belief
add_card(slide, xs[0], card_y, card_w, card_h, accent=TEAL)
add_text(slide, "01", xs[0] + 0.30, card_y + 0.18, 0.55, 0.30, size=18,
         color=TEAL, bold=True, font=FONT_NUM)
add_text(slide, "天气信念", xs[0] + 0.30, card_y + 0.50, 3.20, 0.38, size=18,
         color=INK, bold=True)
add_text(slide, "p(t+1) = p(t)M", xs[0] + 0.30, card_y + 0.98, 3.20, 0.40,
         size=17, color=INK, bold=True)
add_text(slide, "公开 3×3 转移矩阵", xs[0] + 0.30, card_y + 1.36, 3.20, 0.24,
         size=9.5, color=MUTED)
add_bullets(slide, [
    "最新观测做 one-hot 重置",
    "按矩阵逐日推进 0–3 天",
    "输出 4 区 × 3 天气概率",
], xs[0] + 0.30, card_y + 1.72, 3.18, 1.10, size=10.5, gap=4)

# 02 mine decision / sampling
add_card(slide, xs[1], card_y, card_w, card_h, accent=ACCENT)
add_text(slide, "02", xs[1] + 0.30, card_y + 0.18, 0.55, 0.30, size=18,
         color=ACCENT, bold=True, font=FONT_NUM)
add_text(slide, "矿上采样估值", xs[1] + 0.30, card_y + 0.50, 3.20, 0.38,
         size=18, color=INK, bold=True)
add_chip(slide, "256 → 1,024 样本", xs[1] + 0.30, card_y + 0.94, 2.30, 0.28,
         size=9.8)
add_text(slide, "−2,813.30 → −2,801.16", xs[1] + 0.30, card_y + 1.30, 3.30,
         0.38, size=14.5, color=INK, bold=True)
add_text(slide, "验证均分 · N=1,000；只 +12.14 分", xs[1] + 0.30, card_y + 1.69,
         3.25, 0.23, size=9.5, color=MUTED)
add_bullets(slide, [
    "固定条件：只选 mine / return",
    "死亡 52.0% → 51.9%",
    "到矿 91.6%，带金仅 33.0%",
], xs[1] + 0.30, card_y + 1.99, 3.18, 0.95, size=10.5, gap=3)

# 03 joint plan
add_card(slide, xs[2], card_y, card_w, card_h, accent=TEAL)
add_text(slide, "03", xs[2] + 0.30, card_y + 0.18, 0.55, 0.30, size=18,
         color=TEAL, bold=True, font=FONT_NUM)
add_text(slide, "开局联合规划", xs[2] + 0.30, card_y + 0.50, 3.20, 0.38,
         size=18, color=INK, bold=True)
add_chip(slide, "JointAgent", xs[2] + 2.36, card_y + 0.44, 1.12, 0.27,
         fill=PALE_TEAL, color=TEAL, size=9.0)
add_text(slide, "6,324.76", xs[2] + 0.30, card_y + 0.98, 3.20, 0.48, size=26,
         color=TEAL, bold=True, font=FONT_NUM)
add_text(slide, "验证均分 · N=1,000", xs[2] + 0.30, card_y + 1.49, 3.20, 0.23,
         size=9.5, color=MUTED)
add_bullets(slide, [
    "day0 联合选路径 / 帐篷 / 粮水 / 采矿数",
    "两阶段采样：8 粗筛 → top 32 → 64 精估",
    "死亡 13.9% · 到矿 91.1% · 带金 78.2%",
], xs[2] + 0.30, card_y + 1.79, 3.18, 1.12, size=9.8, gap=3)

# bottom insight
add_card(slide, 0.74, 4.86, 7.68, 1.50, fill=PALE_TEAL, line=None, accent=TEAL)
add_text(slide, "关键判断", 1.02, 5.04, 2.0, 0.22, size=10.5, color=TEAL, bold=True)
add_text(slide, "瓶颈不是估值精度，而是出发前资源可行性。", 1.02, 5.34, 7.12, 0.42,
         size=17, color=INK, bold=True)
add_text(slide, "到矿 91.6% 与带金 33.0% 的落差：路能走到矿点，但大多数局带不回黄金。",
         1.02, 5.88, 7.05, 0.26, size=10.2, color=MUTED)

# condition boundary
add_card(slide, 8.60, 4.86, 3.98, 1.50, fill=PALE_ACCENT, line=None, accent=ACCENT)
add_text(slide, "条件边界", 8.88, 5.04, 1.5, 0.22, size=10.5, color=ACCENT_DARK, bold=True)
add_text(slide,
         "固定条件（PACK / 路线冻结）与联合规划不是同条件 A/B；跨条件只说明打开资源决策空间后的结果空间，不计作同条件算法增益。",
         8.88, 5.34, 3.35, 0.88, size=9.4, color=INK, line_spacing=1.06)

add_text(slide, "全部为 balanced 规则 · 验证集 N=1,000 · 模型随机种子 17；固定条件与联合规划的决策边界不同。",
         0.74, 6.58, 10.8, 0.22, size=8.5, color=MUTED)
add_footer(slide, 3, 4)
set_notes(slide,
    "规划线先解决天气不确定。天气预测直接使用公开的 3×3 转移矩阵和每个区域的最新观测，"
    "按矩阵逐日推进，只使用公开信息。到了矿点，我们用一组采样天气路径，对每个候选采矿次数估期望终局分。"
    "一开始以为瓶颈是采样量：固定条件下把 256 增到 1,024，验证 1,000 局的均分只从 −2,813.30 到 −2,801.16，"
    "差 12.14 分，死亡率还是 52%。到矿率有 91.6%，但带金率只有 33%，说明路能走到矿点，问题是出发前的资源安排。"
    "所以我们把决策提前到第一天，做 JointAgent：采购、帐篷、路线和采矿次数一起选，先用 8 个粗样本筛，"
    "再对前 32 个方案用 64 个样本精估，之后按计划执行。验证集 1,000 局均分 6,324.76，死亡 13.9%，带金 78.2%。"
    "注意这是条件不同的结果空间比较，不是同条件算法增益。")

# ---------- slide 2: final selection on 3,300 confirm seeds ----------
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide, BG)
add_header(slide, "04 / 规划线 · 最终选型",
           "最终选型：JointAgent 与 Bellman DP 在 3,300 局上的对比")

add_card(slide, 0.74, 1.60, 11.84, 0.43, fill=PALE_TEAL, line=None)
add_text(slide, "复核集 N=3,300 · confirm-seeds.csv · 非正式 validation/test；所有候选使用同一批种子。",
         0.94, 1.71, 11.4, 0.22, size=10.2, color=TEAL, bold=True)

table_rows = [
    ["方案", "均分", "死亡率", "到矿率", "带金率", "状态"],
    ["JointAgent（我们）", JOINT_MEAN, JOINT_DEATH, JOINT_MINE, JOINT_GOLD, "基线"],
    ["Bellman-score", "8,261.17", "0.70%", "84.00%", "82.70%", "★ 入选"],
    ["Bellman-risk", "8,234.40", "0.48%", "83.48%", "82.36%", "对照"],
]
row_fills = [INK, WHITE, PALE_TEAL, WHITE]
text_colors = {(2, c): INK for c in range(6)}
bold_cells = {(1, 1), (2, 1), (2, 5)}
add_table(slide, table_rows, 0.74, 2.18, 11.84, 2.30,
          col_widths=[3.40, 1.46, 1.46, 1.46, 1.46, 2.60],
          font_size=11.8, row_fills=row_fills, text_colors=text_colors,
          bold_cells=bold_cells, left_cols=(0, 5))

# selection takeaway
add_card(slide, 0.74, 4.78, 11.84, 1.55, fill=PALE_TEAL, line=None, accent=TEAL)
add_text(slide, "选择与取舍", 1.02, 4.94, 2.0, 0.22, size=10.5, color=TEAL, bold=True)
add_text(slide,
         "主选 Bellman-score：本批均分 8,261.17，最高；Bellman-risk 死亡 16 vs 23（0.48% vs 0.70%），均分 −26.77，\n"
         "配对 95% 区间 [−5.70, +56.87] 跨 0；风险版作为奖励设计对照保留。",
         1.02, 5.22, 11.20, 0.56, size=10.6, color=INK, line_spacing=1.07)
add_text(slide, "JointAgent：均分 5,846.33，死亡 16.76%，带金 76.33%，作为我们方案的 3,300 局基线。",
         1.02, 5.82, 11.20, 0.24, size=9.8, color=MUTED)

add_footer(slide, 4, 4)
set_notes(slide,
    "这一页是同一个 3,300 复核种子上 JointAgent 与 Bellman DP 的对比。Bellman-score 的均分 8,261.17，"
    "死亡 0.70%，是本批最高的，所以选它作为主策略。Bellman-risk 用 −17,000 的规划死亡价值换安全，实际评测死亡 "
    "16 局、0.48%，比 score 少 7 局，但均分少 26.77；配对 95% 区间从 −5.70 到 +56.87，跨 0，所以只讲本批均分更高、"
    "risk 死亡更少，不讲均分显著差异。risk 版保留为奖励设计对照。"
    "JointAgent 结果 5,846.33 / 16.76% / 88.97% / 76.33%。注意这是复核集，不是正式 validation/test。")

prs.save(OUT)
print(f"saved {OUT} slides {len(prs.slides)}")
