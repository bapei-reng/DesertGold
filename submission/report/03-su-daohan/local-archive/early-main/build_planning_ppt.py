from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION, XL_MARKER_STYLE
from pptx.chart.data import CategoryChartData
from pptx.enum.dml import MSO_LINE

OUT = "DesertGold_Planning_Presentation.pptx"

# ---------- palette ----------
BG = RGBColor(0xF7, 0xF3, 0xEA)
WHITE = RGBColor(0xFF, 0xFD, 0xF8)
INK = RGBColor(0x17, 0x3E, 0x35)
MUTED = RGBColor(0x6D, 0x78, 0x71)
ACCENT = RGBColor(0xC6, 0x8B, 0x3C)
ACCENT_DARK = RGBColor(0x9C, 0x6B, 0x2C)
TEAL = RGBColor(0x2F, 0x7D, 0x6D)
TERRA = RGBColor(0xB6, 0x5A, 0x3A)
SAND = RGBColor(0xEA, 0xDF, 0xCB)
PALE = RGBColor(0xF0, 0xEA, 0xDD)
PALE_TEAL = RGBColor(0xE3, 0xEF, 0xEB)
PALE_ACCENT = RGBColor(0xF4, 0xE8, 0xD4)
PALE_TERRA = RGBColor(0xF3, 0xE2, 0xDB)
LIGHT_LINE = RGBColor(0xDF, 0xD5, 0xC5)
DARK_BG = RGBColor(0x10, 0x2F, 0x2A)
DARK_CARD = RGBColor(0x18, 0x3B, 0x34)
DARK_LINE = RGBColor(0x2B, 0x51, 0x47)
SKY = RGBColor(0x5F, 0x9E, 0xA7)
HOT = RGBColor(0xD9, 0x8C, 0x3A)
STORM = RGBColor(0x70, 0x7E, 0x77)
FONT = "PingFang SC"
FONT_NUM = "Arial"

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


def add_header(slide, kicker, title, *, dark=False):
    c1 = ACCENT if not dark else ACCENT
    c2 = INK if not dark else SAND
    add_text(slide, kicker, 0.74, 0.34, 8.8, 0.26, size=10.5, color=c1,
             bold=True, font=FONT)
    add_text(slide, title, 0.74, 0.62, 11.9, 0.74, size=27, color=c2,
             bold=True, font=FONT, line_spacing=1.0)
    if not dark:
        ln = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,
                                        Inches(0.74), Inches(1.45),
                                        Inches(12.58), Inches(1.45))
        ln.line.color.rgb = LIGHT_LINE
        ln.line.width = Pt(0.8)


def add_footer(slide, num, total=11):
    add_text(slide, "DesertGold  ·  Planning 模块", 0.74, 7.12, 5.0, 0.22,
             size=8.5, color=MUTED, font=FONT)
    add_text(slide, f"{num:02d} / {total:02d}", 11.86, 7.12, 0.72, 0.22,
             size=8.5, color=MUTED, font=FONT_NUM, align=PP_ALIGN.RIGHT)


def add_table(slide, data, x, y, w, h, *, col_widths, font_size=11.5,
              header=True, first_col_left=True, header_fill=INK,
              header_color=WHITE, body_fills=(WHITE, PALE_TEAL),
              text_colors=None, bold_cols=None):
    rows, cols = len(data), len(data[0])
    shape = slide.shapes.add_table(rows, cols, Inches(x), Inches(y),
                                   Inches(w), Inches(h))
    table = shape.table
    table.first_row = header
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
                p.alignment = PP_ALIGN.LEFT if (c == 0 and first_col_left) else PP_ALIGN.CENTER
                run = p.add_run()
                run.text = line
                run.font.name = FONT
                run.font.size = Pt(font_size)
                if r == 0:
                    run.font.bold = True
                    run.font.color.rgb = header_color
                else:
                    run.font.color.rgb = (text_colors or {}).get((r, c), INK)
                    if bold_cols and c in bold_cols:
                        run.font.bold = True
            cell.fill.solid()
            if r == 0:
                cell.fill.fore_color.rgb = header_fill
            else:
                cell.fill.fore_color.rgb = body_fills[(r - 1) % len(body_fills)]
    for r in range(rows):
        table.rows[r].height = Inches(h / rows)
    return shape


def add_rect(slide, x, y, w, h, color, *, line=None, radius=None):
    shp_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius is not None else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shp_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if radius is not None:
        try:
            shp.adjustments[0] = radius
        except Exception:
            pass
    shp.fill.solid()
    shp.fill.fore_color.rgb = color
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(0.8)
    shp.shadow.inherit = False
    return shp


def add_stacked_bar(slide, x, y, w, h, segments, *, font_size=9.5):
    """segments: list of (fraction in [0,1], label, color)"""
    cur = x
    for frac, label, color in segments:
        sw = w * frac
        add_rect(slide, cur, y, sw, h, color)
        if label and sw > 0.34:
            add_text(slide, label, cur + 0.04, y + 0.05, max(0.1, sw - 0.08), h - 0.08,
                     size=font_size, color=WHITE, bold=True, align=PP_ALIGN.CENTER,
                     valign=MSO_ANCHOR.MIDDLE, font=FONT_NUM)
        cur += sw


def add_progress_row(slide, label, fraction, x, y, *, max_w=2.75, color=TEAL):
    add_text(slide, label, x, y - 0.02, 1.55, 0.3, size=12.5, color=INK)
    track = add_rect(slide, x + 1.62, y + 0.06, max_w, 0.20, PALE_TEAL, radius=0.25)
    add_rect(slide, x + 1.62, y + 0.06, max_w * fraction, 0.20, color, radius=0.25)
    add_text(slide, f"{fraction*100:.1f}%", x + 1.62 + max_w + 0.12, y - 0.02,
             0.62, 0.3, size=12, color=color, bold=True, font=FONT_NUM)


# =====================================================================
# Slide 1 — title
# =====================================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide, DARK_BG)

# decorative belief rings and fields
for d, off, lw in [(5.6, 0.0, 0.9), (4.2, 0.7, 0.7), (2.8, 1.4, 0.6)]:
    ring = slide.shapes.add_shape(MSO_SHAPE.OVAL,
                                  Inches(8.55 + off), Inches(0.80 + off),
                                  Inches(d), Inches(d))
    ring.fill.background()
    ring.line.color.rgb = RGBColor(0x7B, 0x5C, 0x2E)
    ring.line.width = Pt(lw)
    ring.shadow.inherit = False

glow = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(10.35), Inches(4.15),
                              Inches(2.55), Inches(2.55))
glow.fill.solid()
glow.fill.fore_color.rgb = RGBColor(0x1A, 0x45, 0x3B)
glow.line.fill.background()
glow.shadow.inherit = False

# small terrain-like lines on the right
for i, (yy, xx, ww) in enumerate([(5.70, 7.95, 4.35), (5.98, 8.55, 3.92), (6.26, 9.40, 3.40)]):
    ln = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(xx), Inches(yy),
                                    Inches(xx + ww), Inches(yy))
    ln.line.color.rgb = RGBColor(0x24, 0x4A, 0x40)
    ln.line.width = Pt(1)

add_text(slide, "DESERTGOLD  /  PLANNING", 0.92, 0.82, 6.2, 0.30,
         size=11, color=ACCENT, bold=True, font=FONT_NUM)
add_text(slide, "不确定天气下，\n资源规划怎么做？", 0.92, 1.30, 8.30, 2.10,
         size=42, color=SAND, bold=True, font=FONT, line_spacing=1.06)
add_text(slide, "从公开天气矩阵，到可执行的期望分决策", 0.95, 3.57, 7.15, 0.45,
         size=17, color=RGBColor(0xD7, 0xCC, 0xB8), font=FONT)

add_text(slide, "01  天气信念      →      02  候选方案      →      03  蒙特卡洛评估",
         0.95, 4.45, 8.75, 0.34, size=12.5, color=RGBColor(0xC8, 0xB9, 0x9D), font=FONT)

ln = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(0.95), Inches(6.13),
                                 Inches(6.25), Inches(6.13))
ln.line.color.rgb = RGBColor(0x3B, 0x5B, 0x4F)
ln.line.width = Pt(0.8)
add_text(slide, "Planning 模块  ·  方法与结果", 0.95, 6.32, 5.0, 0.26,
         size=11, color=RGBColor(0xB7, 0xAA, 0x95), font=FONT)
add_text(slide, "2026.12.23", 6.05, 6.32, 1.50, 0.26, size=11,
         color=RGBColor(0xB7, 0xAA, 0x95), font=FONT_NUM)
add_text(slide, "01 / 11", 11.70, 7.10, 0.88, 0.24, size=9, color=RGBColor(0x7F, 0x94, 0x89),
         font=FONT_NUM, align=PP_ALIGN.RIGHT)

notes = slide.notes_slide.notes_text_frame
notes.text = ("今天汇报 planning 模块，不重复游戏规则，也不介绍强化学习方法。"
              "主线是：我们如何用公开信息形成天气信念，如何生成候选方案，"
              "以及如何用蒙特卡洛期望分选择决策；最后给出两组实验的结果和边界。")

# =====================================================================
# Slide 2 — scope
# =====================================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide, BG)
add_header(slide, "02  /  问题范围", "规划问题：只使用公开信息，做可执行的决策")

add_card(slide, 0.75, 1.68, 5.85, 2.02, accent=TEAL)
add_text(slide, "目标", 1.03, 1.84, 1.0, 0.24, size=10.5, color=TEAL, bold=True)
add_text(slide, "max  E[终局得分]", 1.03, 2.10, 5.10, 0.48, size=22, color=INK, bold=True, font=FONT)
add_bullets(slide, [
    "死亡 −10,000；超时 0；结算 = 剩余现金 + 当日金价 × 金重",
    "失败局计入总体均分；不删除样本",
], 1.03, 2.74, 5.25, 0.82, size=12.2, gap=3, line_spacing=1.05)

add_card(slide, 6.72, 1.68, 5.86, 2.02, accent=ACCENT)
add_text(slide, "信息边界", 7.00, 1.84, 1.4, 0.24, size=10.5, color=ACCENT_DARK, bold=True)
add_bullets(slide, [
    "可见：地形、公开转移矩阵、初始天气、当前状态与历史观测",
    "不可见：未来天气、隐藏种子、未来动作结果",
    "策略只接收合法观测；预测与模拟都只读公开信息",
], 7.00, 2.12, 5.25, 1.35, size=12.2, bullet=ACCENT, gap=2, line_spacing=1.04)

add_card(slide, 0.75, 3.95, 5.85, 2.30, accent=TEAL)
add_text(slide, "固定条件  ·  主实验", 1.03, 4.10, 3.5, 0.26, size=10.5, color=TEAL, bold=True)
add_bullets(slide, [
    "固定 PACK：40 食 / 20 水 / 1 指南针；无帐篷",
    "固定路线；不村庄购物；有合法补水即补满",
    "唯一变化：矿上 mine / return",
    "对照：fixed 256 · adaptive 256 · sample1024",
], 1.03, 4.40, 5.25, 1.47, size=12.2, bullet=TEAL, gap=2, line_spacing=1.02)

add_card(slide, 6.72, 3.95, 5.86, 2.30, accent=ACCENT)
add_text(slide, "自由扩展  ·  条件单列", 7.00, 4.10, 3.8, 0.26, size=10.5, color=ACCENT_DARK, bold=True)
add_bullets(slide, [
    "day0 采购食物 / 水 / 帐篷 / 指南针",
    "候选路径经过 0–2 个村庄 / 绿洲",
    "村庄买粮水、绿洲补水、按计划采矿",
    "采购、装备、路线与采矿次数联合规划",
], 7.00, 4.40, 5.25, 1.47, size=12.2, bullet=ACCENT, gap=2, line_spacing=1.02)

add_card(slide, 0.75, 6.45, 11.83, 0.48, fill=PALE_ACCENT, line=None)
add_text(slide, "两个条件共享同一目标函数，但决策空间不同；跨条件结果只描述总体结果空间，不作为同条件算法增益。",
         0.98, 6.56, 11.4, 0.26, size=11, color=ACCENT_DARK, bold=True)
add_footer(slide, 2)
slide.notes_slide.notes_text_frame.text = (
    "我们的规划器只接收公开信息：公开矩阵、初始天气、当前状态和历史观测。"
    "先明确两组条件：固定条件只在矿上选 mine/return；自由扩展把采购、装备、路径和采矿次数一起规划。"
    "两者不是同条件 A/B，所以结果要分开展示。"
)

# =====================================================================
# Slide 3 — method overview
# =====================================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide, BG)
add_header(slide, "03  /  方法总览", "方法骨架：把不确定性变成可比较的期望分数")

card_xs = [0.75, 4.71, 8.67]
card_w = 3.66
card_labels = [
    ("01", "天气信念", TEAL, [
        "公开矩阵 + 初始天气 + 逐区最新观测",
        "逐日推进未来 0–3 天的边际分布",
        "只读公开信息，不读取未来天气",
        "输出 4 个区域 × 3 种天气的概率表",
    ]),
    ("02", "候选方案", ACCENT, [
        "固定条件：k=0..3 次采矿 + 立即返程",
        "自由扩展：路径 / 帐篷 / 粮水 / 采矿数",
        "所有候选都可完整模拟到终局",
        "固定与自由共用同一套模拟器",
    ]),
    ("03", "蒙特卡洛评估", TEAL, [
        "同一批天气路径同时评估所有候选",
        "模拟到终局，比较平均分",
        "必死剪枝；自适应用两折交叉拟合",
        "输出均分、死亡率、结算率与标准误",
    ]),
]
for x, (num, label, color, items) in zip(card_xs, card_labels):
    add_card(slide, x, 1.68, card_w, 3.30, fill=WHITE)
    add_text(slide, num, x + 0.25, 1.82, 0.55, 0.35, size=16, color=color, bold=True, font=FONT_NUM)
    add_text(slide, label, x + 0.25, 2.15, 3.0, 0.38, size=19, color=INK, bold=True)
    add_bullets(slide, items, x + 0.25, 2.72, 3.10, 1.95, size=12.2, bullet=color, gap=4, line_spacing=1.03)

for x in (4.44, 8.40):
    arrow = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x), Inches(3.05),
                                   Inches(0.22), Inches(0.34))
    arrow.fill.solid()
    arrow.fill.fore_color.rgb = ACCENT
    arrow.line.fill.background()
    arrow.shadow.inherit = False

add_card(slide, 0.75, 5.25, 5.95, 1.30, fill=DARK_CARD, line=DARK_LINE)
add_text(slide, "决策规则", 1.00, 5.39, 1.2, 0.22, size=9.5, color=ACCENT, bold=True)
add_text(slide, "a* = argmax_a  (1/N) Σ_i  S( simulate(s, a, w_i) )",
         1.00, 5.67, 5.50, 0.42, size=16.5, color=WHITE, font=FONT_NUM)
add_text(slide, "S：终局分；w_i：从公开信息采样的天气路径", 1.00, 6.12, 5.45, 0.22,
         size=9.5, color=RGBColor(0xB9, 0xC8, 0xBF))

add_card(slide, 6.90, 5.25, 5.68, 1.30, fill=PALE_TEAL, line=None)
add_text(slide, "样本共享，比较更稳", 7.15, 5.40, 3.0, 0.30, size=12, color=TEAL, bold=True)
add_text(slide, "同一批天气路径同时评估所有候选；比较的是同一组世界里的相对好。\n实现以可复现的规划求解为主，不引入额外训练权重。",
         7.15, 5.73, 5.15, 0.65, size=10.5, color=INK, line_spacing=1.05)
add_footer(slide, 3)
slide.notes_slide.notes_text_frame.text = (
    "方法只有三层：先形成天气信念，再生成候选方案，最后用共享天气样本做蒙特卡洛评估。"
    "选择规则是取平均终局分最高的方案。这样同一个候选方案的比较都在同一批世界中进行，减少噪声。"
    "实现选择是直接做规划求解，不额外训练回归或强化学习权重。"
)

# =====================================================================
# Slide 4 — weather model
# =====================================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide, BG)
add_header(slide, "04  /  方法 · 天气", "天气预测：用公开矩阵做信念传播")

add_card(slide, 0.75, 1.68, 5.25, 4.72, accent=TEAL)
add_text(slide, "每个区域独立更新", 1.02, 1.82, 3.4, 0.26, size=10.5, color=TEAL, bold=True)
add_text(slide, "p(t+1) = p(t) × M", 1.02, 2.14, 4.60, 0.46, size=22, color=INK, bold=True, font=FONT_NUM)
add_text(slide, "Mᵢⱼ = 公开转移权重 / 20；行和为 20", 1.02, 2.60, 4.55, 0.26, size=11, color=MUTED)
add_bullets(slide, [
    "每个区域记录最新观测（天气、日期）；新观测到来即重置为 one-hot",
    "没有新观测时，按公开矩阵逐日迭代",
    "完整重放历史：结果与查询顺序无关，重复查询不重复计证据",
    "只依赖 matrix / initial / history；隐藏矩阵模式未启用",
    "输出：4 个区域 × 3 种天气的概率表",
], 1.02, 3.04, 4.58, 2.85, size=12.2, bullet=TEAL, gap=6, line_spacing=1.06)

# matrix table
add_text(slide, "示例：公开转移矩阵（权重）", 6.28, 1.80, 3.4, 0.28, size=10.5, color=ACCENT_DARK, bold=True)
matrix = [["从 / 到", "晴", "高温", "风暴"],
          ["晴", "2", "11", "7"],
          ["高温", "2", "4", "14"],
          ["风暴", "8", "1", "11"]]
# heatmap shades for the 3x3 values
def heat(v):
    # light -> accent; v in [1, 14]
    t = max(0.0, min(1.0, (v - 1) / 13))
    start = (0xF7, 0xF3, 0xEA)
    end = (0xD4, 0x9A, 0x4B)
    return RGBColor(*(int(start[i] + (end[i] - start[i]) * t) for i in range(3)))

shape = slide.shapes.add_table(4, 4, Inches(6.28), Inches(2.10), Inches(2.80), Inches(1.48))
tbl = shape.table
for i, cw in enumerate([1.0, 0.6, 0.6, 0.6]):
    tbl.columns[i].width = Inches(cw)
for r in range(4):
    for c in range(4):
        cell = tbl.cell(r, c)
        cell.margin_left = cell.margin_right = Inches(0.04)
        cell.margin_top = cell.margin_bottom = Inches(0.02)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf = cell.text_frame
        tf.clear()
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        run = p.add_run()
        run.text = matrix[r][c]
        run.font.name = FONT
        run.font.size = Pt(10.5)
        run.font.bold = (r == 0 or c == 0)
        run.font.color.rgb = WHITE if r == 0 or c == 0 else INK
        cell.fill.solid()
        if r == 0 or c == 0:
            cell.fill.fore_color.rgb = INK
        else:
            val = int(matrix[r][c])
            cell.fill.fore_color.rgb = heat(val)
            if val >= 12:
                run.font.color.rgb = WHITE
    tbl.rows[r].height = Inches(0.37)

# forecast callout
add_card(slide, 9.45, 1.78, 3.13, 1.82, fill=PALE_TEAL, line=None)
add_text(slide, "从观测到预测", 9.68, 1.92, 2.4, 0.26, size=10.5, color=TEAL, bold=True)
add_text(slide, "示例：初始风暴", 9.68, 2.20, 2.5, 0.26, size=11, color=MUTED)
add_text(slide, "1 天后：40% 晴 / 5% 高温 / 55% 风暴", 9.68, 2.54, 2.60, 0.74,
         size=12.2, color=INK, bold=True, line_spacing=1.08)
add_text(slide, "区域 0；seed 1000000", 9.68, 3.28, 2.5, 0.20, size=8.8, color=MUTED)

# chart
add_text(slide, "区域 0 的边际预测（0–3 天后）", 6.28, 3.76, 4.2, 0.26,
         size=10.5, color=ACCENT_DARK, bold=True)
chart_data = CategoryChartData()
chart_data.categories = ["0 天", "+1 天", "+2 天", "+3 天"]
chart_data.add_series("晴", (0.0, 0.4, 0.265, 0.243))
chart_data.add_series("高温", (0.0, 0.05, 0.258, 0.221))
chart_data.add_series("风暴", (1.0, 0.55, 0.478, 0.536))
chart = slide.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS,
                               Inches(6.25), Inches(4.02), Inches(6.30), Inches(2.18),
                               chart_data).chart
chart.has_legend = True
chart.legend.position = XL_LEGEND_POSITION.BOTTOM
chart.legend.include_in_layout = False
chart.font.name = FONT
chart.font.size = Pt(9.5)
chart.value_axis.minimum_scale = 0
chart.value_axis.maximum_scale = 1.0
chart.value_axis.tick_labels.number_format = "0%"
chart.value_axis.tick_labels.number_format_is_linked = False
chart.value_axis.has_major_gridlines = True
chart.value_axis.major_gridlines.format.line.color.rgb = LIGHT_LINE
chart.value_axis.major_gridlines.format.line.width = Pt(0.5)
chart.category_axis.has_major_gridlines = False
for s, color in zip(chart.series, (SKY, HOT, STORM)):
    s.format.line.color.rgb = color
    s.format.line.width = Pt(2.2)
    s.smooth = False
    s.marker.style = XL_MARKER_STYLE.CIRCLE
    s.marker.size = 6
    s.marker.format.fill.solid()
    s.marker.format.fill.fore_color.rgb = color
    s.marker.format.line.color.rgb = color
add_text(slide, "示例：seed 1000000，区域 0；仅用于说明信念更新机制，不作为精度评估。",
         0.75, 6.57, 8.0, 0.22, size=9, color=MUTED)
add_footer(slide, 4)
slide.notes_slide.notes_text_frame.text = (
    "天气模块只做一件事：把公开矩阵和已观测历史变成每个区域未来的天气分布。"
    "每个区域以自己的最新观测为起点，按公开矩阵迭代；新观测到来时重置该区域。"
    "右侧用一个示例展示：初始是风暴时，一阶分布会立刻变成 40% 晴、5% 高温、55% 风暴。"
    "这里不读取未来天气；示例仅用于解释更新机制，本页不报告预测准确率。"
)

# =====================================================================
# Slide 5 — fixed condition policy
# =====================================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide, BG)
add_header(slide, "05  /  方法 · 固定条件", "固定条件：把矿上决策变成 4 个期望分数的比较")

add_card(slide, 0.75, 1.68, 5.55, 4.92, accent=TEAL)
add_chip(slide, "固定 PACK 40 食 / 20 水 / 1 指南针 · 无帐篷 · 固定路线 · 不村庄采购",
         0.98, 1.80, 5.08, 0.36, fill=PALE_TEAL, color=TEAL, size=9.6)
add_card(slide, 0.98, 2.36, 5.08, 0.95, fill=DARK_CARD, line=DARK_LINE, radius=0.05)
add_text(slide, "V(k) = (1/N) Σᵢ S( simulate(s, k, wᵢ) )", 1.18, 2.53, 4.75, 0.34,
         size=15.2, color=WHITE, font=FONT_NUM)
add_text(slide, "k = 0, 1, 2, 3；选择 argmax_k V(k)", 1.18, 2.93, 4.4, 0.22,
         size=9.4, color=RGBColor(0xB9, 0xC8, 0xBF))
add_bullets(slide, [
    "所有 k 共享同一批采样天气路径，降低比较噪声",
    "采矿不再合法时提前返程；死亡 −10,000，超时 0",
    "unavoidable_death 先证明必死，直接跳过模拟",
    "adaptive：两折交叉拟合，按已观测次日天气选择继续采矿次数",
    "每次采完后再在新状态重新估值",
    "输出：每个 k 的均分、死亡率、结算率与标准误",
], 0.98, 3.56, 5.00, 2.52, size=12.0, bullet=TEAL, gap=5, line_spacing=1.04)

add_text(slide, "一次真实决策：测试集 seed 2000000", 6.55, 1.78, 5.2, 0.26,
         size=10.5, color=ACCENT_DARK, bold=True)
chart_data = CategoryChartData()
chart_data.categories = ["k=0", "k=1", "k=2", "k=3"]
chart_data.add_series("期望终局分", (140.0, 4640.0, 8140.0, 9188.75))
chart = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,
                               Inches(6.45), Inches(2.02), Inches(6.05), Inches(2.85),
                               chart_data).chart
chart.has_legend = False
chart.has_title = True
chart.chart_title.text_frame.text = "期望终局分（256 个天气样本）"
chart.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(10)
chart.chart_title.text_frame.paragraphs[0].runs[0].font.bold = False
chart.chart_title.text_frame.paragraphs[0].runs[0].font.color.rgb = MUTED
chart.font.name = FONT
chart.font.size = Pt(10)
chart.value_axis.minimum_scale = 0
chart.value_axis.maximum_scale = 10000
chart.value_axis.tick_labels.number_format = "#,##0"
chart.value_axis.tick_labels.number_format_is_linked = False
chart.value_axis.has_major_gridlines = True
chart.value_axis.major_gridlines.format.line.color.rgb = LIGHT_LINE
chart.value_axis.major_gridlines.format.line.width = Pt(0.5)
chart.category_axis.has_major_gridlines = False
plot = chart.plots[0]
plot.gap_width = 55
plot.has_data_labels = True
plot.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
plot.data_labels.number_format = "#,##0.##"
plot.data_labels.number_format_is_linked = False
plot.data_labels.font.name = FONT_NUM
plot.data_labels.font.size = Pt(9.5)
plot.data_labels.font.color.rgb = INK
series = chart.series[0]
for idx, color in enumerate((SAND, SAND, SAND, TEAL)):
    pt = series.points[idx]
    pt.format.fill.solid()
    pt.format.fill.fore_color.rgb = color

add_card(slide, 6.55, 5.05, 5.95, 1.55, fill=PALE_ACCENT, line=None)
add_text(slide, "为什么不是“看天气下注”？", 6.80, 5.20, 4.0, 0.30,
         size=12, color=ACCENT_DARK, bold=True)
add_text(slide, "天气概率、距离、补给、价格与死亡惩罚一起进入终局模拟；\n单步贪婪无法表达返程约束与尾部风险。",
         6.80, 5.55, 5.35, 0.72, size=11, color=INK, line_spacing=1.08)
add_footer(slide, 5)
slide.notes_slide.notes_text_frame.text = (
    "固定条件下，矿上决策只比较四件事：再采 0、1、2、3 次后立刻按固定路线返程。"
    "所有候选共享同一批采样天气路径，用平均终局分选最大。示例中 k=3 的期望分最高，因此选择继续采。"
    "adaptive 版本进一步把采样世界分两折，用一侧学习次日天气条件下的继续策略，在另一侧评估，避免信息泄漏。"
)

# =====================================================================
# Slide 6 — joint plan
# =====================================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide, BG)
add_header(slide, "06  /  方法 · 自由扩展", "自由扩展：把采购、路线、装备和采矿绑成一个计划")

add_card(slide, 0.75, 1.68, 5.90, 4.42, accent=ACCENT)
add_text(slide, "候选路径：直达 / 经 1 个 / 经 2 个补给点", 0.98, 1.82, 5.2, 0.26,
         size=10.5, color=ACCENT_DARK, bold=True)

# route lines first
def route_line(x1, y1, x2, y2, color, *, dashed=False, width=1.8):
    ln = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1),
                                    Inches(x2), Inches(y2))
    ln.line.color.rgb = color
    ln.line.width = Pt(width)
    if dashed:
        ln.line.dash_style = MSO_LINE.DASH
    return ln

base = (1.55, 3.92)
oasis = (2.95, 2.83)
village = (4.05, 4.55)
mine = (5.80, 3.22)
route_line(*base, *mine, RGBColor(0xC9, 0xBE, 0xAC), dashed=True, width=1.4)
route_line(*base, *oasis, TEAL, width=2.0)
route_line(*oasis, *mine, TEAL, width=2.0)
route_line(*base, *village, ACCENT, width=2.0)
route_line(*village, *mine, ACCENT, width=2.0)

def route_node(center, label, fill, r=0.34, color=WHITE, size=9.2, shape=MSO_SHAPE.OVAL):
    cx, cy = center
    shp = slide.shapes.add_shape(shape, Inches(cx - r), Inches(cy - r),
                                 Inches(2 * r), Inches(2 * r))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    shp.line.color.rgb = BG
    shp.line.width = Pt(1.2)
    shp.shadow.inherit = False
    tf = shp.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = label
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = True
    run.font.color.rgb = color

route_node(base, "营地", INK, shape=MSO_SHAPE.OVAL)
route_node(oasis, "绿洲", TEAL, shape=MSO_SHAPE.OVAL)
route_node(village, "村庄", ACCENT, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
route_node(mine, "金山", TERRA, shape=MSO_SHAPE.DIAMOND)

# arrows on main paths
for (x, y) in [(2.25, 3.30), (4.35, 2.95), (4.60, 4.28)]:
    pass

add_text(slide, "虚线：直达对照     绿色：经绿洲     金色：经村庄 / 绿洲",
         0.98, 5.40, 5.25, 0.24, size=9.2, color=MUTED)
add_text(slide, "原路返回；绿洲自动补水；村庄按 2× 价格补货",
         0.98, 5.72, 5.25, 0.24, size=9.2, color=MUTED)

add_card(slide, 6.85, 1.68, 5.73, 4.42, accent=TEAL)
add_text(slide, "day0 选一个联合计划", 7.10, 1.82, 4.2, 0.26,
         size=10.5, color=TEAL, bold=True)
add_card(slide, 7.08, 2.14, 5.25, 0.72, fill=DARK_CARD, line=DARK_LINE, radius=0.05)
add_text(slide, "max E[ S( path, k, tent, food, water, compass=1 ) ]",
         7.28, 2.32, 4.90, 0.33, size=14.2, color=WHITE, font=FONT_NUM)
add_bullets(slide, [
    "路径：直达 / 经 1 个 / 经 2 个补给点",
    "装备：帐篷 ∈ {0,1}；指南针必带；采矿 k ≤ 6",
    "需求估计：25% 风暴 / 高温余量；帐篷降低耗水",
    "两阶段蒙卡：8 样本粗筛 → top 32 → 独立 64 样本",
    "执行：day0 采购；绿洲补满；村庄 2× 补货；按计划采矿；返程结算",
    "输出：每个候选计划的期望终局分与失败率",
], 7.10, 3.14, 5.15, 2.65, size=11.8, bullet=TEAL, gap=5, line_spacing=1.03)

add_card(slide, 0.75, 6.28, 11.83, 0.55, fill=PALE_ACCENT, line=None)
add_text(slide, "当前实现：计划在 day0 选定，执行中不重新搜索；无可行计划回退固定 Agent（验证集 fallback ≈ 1.1%）。",
         0.98, 6.42, 11.25, 0.26, size=10.8, color=ACCENT_DARK, bold=True)
add_footer(slide, 6)
slide.notes_slide.notes_text_frame.text = (
    "自由扩展把 day0 的采购、装备、路径和采矿次数放在一个计划里，用同一套蒙特卡洛期望分选。"
    "候选路径包括直达、经一个补给点、经两个补给点；补给点可以是村庄或绿洲。"
    "执行时绿洲补水、村庄按两倍价格买粮水；当前实现是静态计划，执行中不重新搜索。"
)

# =====================================================================
# Slide 7 — protocol
# =====================================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide, BG)
add_header(slide, "07  /  评估口径", "实验口径：不同条件分开比较，结果才可解释")

split_cards = [
    ("开发", "0 – 499", "500 局  ·  调参", PALE, INK),
    ("验证", "1,000,000 – 1,000,999", "1,000 局  ·  确认配置", PALE_TEAL, TEAL),
    ("测试", "2,000,000 – 2,000,499", "500 局  ·  冻结提交", PALE_ACCENT, ACCENT_DARK),
]
for i, (label, seeds, note, fill, color) in enumerate(split_cards):
    x = 0.75 + i * 4.05
    add_card(slide, x, 1.68, 3.75, 1.18, fill=fill, line=None)
    add_text(slide, label, x + 0.22, 1.80, 1.2, 0.28, size=11, color=color, bold=True)
    add_text(slide, seeds, x + 0.22, 2.09, 3.30, 0.34, size=14.3, color=INK, bold=True, font=FONT_NUM)
    add_text(slide, note, x + 0.22, 2.48, 3.30, 0.22, size=9.2, color=MUTED)

add_card(slide, 0.75, 3.14, 5.85, 1.95, accent=TEAL)
add_text(slide, "固定条件  ·  同一路线，只换矿上决策", 1.03, 3.28, 4.8, 0.26,
         size=10.5, color=TEAL, bold=True)
add_bullets(slide, [
    "fixed 256 · adaptive 256 · sample1024",
    "固定 PACK、固定路线、不村庄采购",
    "所有变体共享同一公开矩阵与装备",
    "到矿后只选 mine / return；其余动作不变",
], 1.03, 3.58, 5.15, 1.25, size=11.5, bullet=TEAL, gap=3, line_spacing=1.02)

add_card(slide, 6.72, 3.14, 5.86, 1.95, accent=ACCENT)
add_text(slide, "自由扩展  ·  条件不同，单独报告", 7.00, 3.28, 4.9, 0.26,
         size=10.5, color=ACCENT_DARK, bold=True)
add_bullets(slide, [
    "day0 联合计划：采购、帐篷、路径、采矿数",
    "村庄 2× 价格、绿洲补满；不是同条件 A/B",
    "验证集 N=1000；开发集另跑 model seed 29/43",
    "跨条件分数差只说明结果空间，不是同条件增益",
], 7.00, 3.58, 5.15, 1.25, size=11.5, bullet=ACCENT, gap=3, line_spacing=1.02)

add_card(slide, 0.75, 5.35, 11.83, 1.35, fill=WHITE, line=LIGHT_LINE)
add_text(slide, "统一指标", 1.00, 5.50, 1.3, 0.25, size=10.5, color=ACCENT_DARK, bold=True)
for i, label in enumerate(["均分", "死亡率", "到达率", "带金结算率", "空手结算率", "决策耗时"]):
    x = 1.00 + i * 1.78
    add_chip(slide, label, x, 5.80, 1.56, 0.36, fill=PALE, color=INK, size=9.8, line=LIGHT_LINE)
add_text(slide, "测试集冻结提交 ca0c4cf  ·  同种子配对  ·  失败局全部计入  ·  模型随机种子 17",
         1.00, 6.28, 11.2, 0.24, size=9.5, color=MUTED)
add_footer(slide, 7)
slide.notes_slide.notes_text_frame.text = (
    "实验分三层：开发集调参，验证集确认配置，测试集在冻结提交上一次性跑 500 局。"
    "固定条件与自由扩展分开：前者只换矿上决策，后者重新开放采购、装备、路径和补给。"
    "指标统一用均分、死亡率、到达率、带金率、空手率和决策耗时；失败局全部计入。"
)

# =====================================================================
# Slide 8 — fixed results
# =====================================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide, BG)
add_header(slide, "08  /  结果 · 固定条件", "结果一：固定条件下，增大采样没有改变结论")

data = [
    ["方案", "验证均分\nN=1000", "验证死亡", "测试均分\nN=500", "测试死亡", "测试带金率", "测试空手率", "测试决策耗时\nms / 行动"],
    ["fixed · 256", "−2,813.30", "52.0%", "−2,472.88", "49.2%", "33.8%", "17.0%", "0.303"],
    ["adaptive · 256", "−2,817.80", "52.0%", "−2,472.88", "49.2%", "33.8%", "17.0%", "0.306"],
    ["fixed · 1024", "−2,801.16", "51.9%", "−2,443.60", "49.0%", "34.2%", "16.8%", "1.182"],
]
add_table(slide, data, 0.75, 1.68, 11.83, 1.95,
          col_widths=[1.68, 1.54, 1.18, 1.54, 1.18, 1.52, 1.52, 1.67],
          font_size=11.5, first_col_left=True)
add_text(slide, "测试集：到矿 90.4%，但只有 33.8% 带金结算；死亡仍接近一半。",
         0.78, 3.78, 11.0, 0.28, size=11, color=ACCENT_DARK, bold=True)

add_text(slide, "测试集终局构成（fixed · 256）", 0.78, 4.22, 4.0, 0.24,
         size=10.5, color=MUTED, bold=True)
add_stacked_bar(slide, 0.78, 4.52, 5.55, 0.42,
                [(0.492, "死亡 49.2%", TERRA), (0.338, "带金 33.8%", TEAL),
                 (0.170, "空手 17.0%", ACCENT)])
add_text(slide, "验证集与测试集的结论一致：死亡率约 49–52%，带金结算率约 33%。",
         0.78, 5.10, 5.55, 0.44, size=10.4, color=MUTED, line_spacing=1.05)

add_card(slide, 6.66, 4.15, 2.83, 1.65, fill=PALE_TEAL, line=None)
add_text(slide, "+29.3", 6.90, 4.30, 2.20, 0.56, size=28, color=TEAL, bold=True, font=FONT_NUM)
add_text(slide, "测试均分：fixed 256 → 1024", 6.90, 4.92, 2.25, 0.36,
         size=9.7, color=INK, line_spacing=1.02)
add_text(slide, "死亡 49.2% → 49.0%", 6.90, 5.34, 2.20, 0.22, size=9.2, color=MUTED)

add_card(slide, 9.64, 4.15, 2.94, 1.65, fill=PALE_ACCENT, line=None)
add_text(slide, "0.00", 9.88, 4.30, 2.25, 0.56, size=28, color=ACCENT_DARK, bold=True, font=FONT_NUM)
add_text(slide, "测试均分差：adaptive − fixed", 9.88, 4.92, 2.35, 0.36,
         size=9.7, color=INK, line_spacing=1.02)
add_text(slide, "两个变体总体指标相同", 9.88, 5.34, 2.20, 0.22, size=9.2, color=MUTED)

add_card(slide, 6.66, 5.95, 5.92, 0.82, fill=DARK_CARD, line=DARK_LINE)
add_text(slide, "瓶颈不是采样精度，而是资源可行性", 6.92, 6.10, 5.4, 0.30,
         size=12.4, color=SAND, bold=True)
add_text(slide, "在固定采购与路线下，更细的估值或条件策略无法改变供给上限。",
         6.92, 6.42, 5.35, 0.24, size=9.3, color=RGBColor(0xB9, 0xC8, 0xBF))
add_footer(slide, 8)
slide.notes_slide.notes_text_frame.text = (
    "固定条件的结果很清楚：验证和测试的死亡都在 50% 左右，带金结算约三分之一。"
    "把采样从 256 提到 1024，测试均分只从 -2472.88 到 -2443.60，增益约 29 分；adaptive 与 fixed 几乎完全相同。"
    "这说明我们优化的是估值层，但固定 PACK 和路线已经决定了结果上限，资源可行性才是瓶颈。"
)

# =====================================================================
# Slide 9 — free-extension results
# =====================================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide, BG)
add_header(slide, "09  /  结果 · 自由扩展", "结果二：自由扩展显著改善了总体结果空间")

add_card(slide, 0.75, 1.58, 11.83, 0.42, fill=PALE_ACCENT, line=None)
add_text(slide, "条件不同：固定条件与自由扩展不是同条件 A/B；这里比较的是“把规划范围打开后能达到的结果空间”。",
         0.98, 1.69, 11.30, 0.22, size=10.2, color=ACCENT_DARK, bold=True)

metric_cards = [
    ("验证均分  ·  N=1000", "固定  −2,813.30", "自由  6,324.76", TEAL),
    ("验证死亡", "固定  52.0%", "自由  13.9%", TERRA),
    ("验证带金结算", "固定  33.0%", "自由  78.2%", TEAL),
]
for i, (label, fixed, free, color) in enumerate(metric_cards):
    x = 0.75 + i * 4.05
    add_card(slide, x, 2.15, 3.75, 1.34, fill=WHITE, line=LIGHT_LINE)
    add_text(slide, label, x + 0.22, 2.28, 2.8, 0.24, size=9.7, color=MUTED, bold=True)
    add_text(slide, fixed, x + 0.22, 2.55, 2.7, 0.28, size=11.5, color=MUTED, font=FONT_NUM)
    add_text(slide, free, x + 0.22, 2.83, 3.1, 0.46, size=22, color=color, bold=True, font=FONT_NUM)

add_text(slide, "终局构成（验证集，1000 局）", 0.78, 3.68, 4.0, 0.24,
         size=10.5, color=MUTED, bold=True)
# legend
for i, (label, color) in enumerate([("死亡", TERRA), ("带金结算", TEAL), ("空手结算", ACCENT)]):
    add_rect(slide, 0.80 + i * 1.55, 4.03, 0.13, 0.13, color)
    add_text(slide, label, 0.98 + i * 1.55, 3.99, 1.2, 0.22, size=9.2, color=MUTED)
add_text(slide, "固定", 0.80, 4.38, 0.62, 0.27, size=10.5, color=INK, bold=True)
add_stacked_bar(slide, 1.48, 4.36, 4.85, 0.35,
                [(0.520, "", TERRA), (0.330, "", TEAL), (0.150, "", ACCENT)])
add_text(slide, "自由", 0.80, 4.88, 0.62, 0.27, size=10.5, color=INK, bold=True)
add_stacked_bar(slide, 1.48, 4.86, 4.85, 0.35,
                [(0.139, "", TERRA), (0.782, "", TEAL), (0.079, "", ACCENT)])
add_text(slide, "自由扩展：帐篷 94.5% · 经绿洲 89.9% · 村庄补给 60.9%",
         0.80, 5.44, 5.75, 0.44, size=10.1, color=MUTED, line_spacing=1.05)

add_text(slide, "最终测试（N=500，冻结提交）", 7.20, 3.83, 4.8, 0.24,
         size=10.5, color=MUTED, bold=True)
test_data = [
    ["方案", "均分", "死亡", "到达", "带金"],
    ["fixed", "−2,472.88", "49.2%", "90.4%", "33.8%"],
    ["joint", "5,657.71", "17.8%", "86.8%", "75.4%"],
]
add_table(slide, test_data, 7.18, 4.12, 5.38, 1.28,
          col_widths=[0.88, 1.20, 0.90, 0.90, 0.90], font_size=10.5,
          first_col_left=True, body_fills=(WHITE, PALE_TEAL))
add_text(slide, "测试集方向与验证集一致；自由扩展的死亡从 49.2% 降到 17.8%。",
         7.20, 5.55, 5.35, 0.38, size=9.8, color=MUTED, line_spacing=1.04)

add_card(slide, 0.75, 5.95, 11.83, 0.82, fill=DARK_CARD, line=DARK_LINE)
add_text(slide, "条件不同，但结果空间被打开：死亡减半以下，带金结算率翻倍以上。",
         1.00, 6.08, 11.2, 0.30, size=13, color=SAND, bold=True)
add_text(slide, "自由扩展的收益主要来自开局资源分配（采购、装备、补给点与路径），不是矿上单步决策。",
         1.00, 6.40, 11.2, 0.22, size=9.5, color=RGBColor(0xB9, 0xC8, 0xBF))
add_footer(slide, 9)
slide.notes_slide.notes_text_frame.text = (
    "自由扩展在验证集上的均分是 6324.76，固定条件是 -2813.30；死亡率从 52.0% 降到 13.9%，带金率从 33.0% 提高到 78.2%。"
    "最终测试上均分 5657.71，死亡 17.8%。要强调条件不同，这不是同条件算法 A/B，而是打开采购与路线后能到达的结果空间。"
    "收益主要不是来自矿上那一步，而是开局资源分配。"
)

# =====================================================================
# Slide 10 — insight & risk
# =====================================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide, BG)
add_header(slide, "10  /  解读", "增益来自哪里，剩余风险在哪里")

add_card(slide, 0.75, 1.68, 5.55, 4.45, accent=TEAL)
add_text(slide, "自由扩展在做什么", 1.02, 1.82, 3.5, 0.28, size=10.5, color=TEAL, bold=True)
add_text(slide, "验证集 1000 局", 1.02, 2.10, 1.7, 0.22, size=9.2, color=MUTED)
add_progress_row(slide, "帐篷使用率", 0.945, 1.00, 2.55)
add_progress_row(slide, "行程经绿洲", 0.899, 1.00, 3.08)
add_progress_row(slide, "村庄补给", 0.609, 1.00, 3.61)
add_progress_row(slide, "无计划回退", 0.011, 1.00, 4.14, color=MUTED)
add_text(slide, "平均采矿 2.48 天  ·  平均规划 73.7 ms / 局", 1.02, 4.95, 5.0, 0.30,
         size=11, color=INK, bold=True)
add_text(slide, "采购、装备、路径和补给点是一起选的；大部分计划会带帐篷，并经过绿洲。",
         1.02, 5.35, 4.75, 0.46, size=9.9, color=MUTED, line_spacing=1.05)

add_card(slide, 6.65, 1.68, 5.95, 2.05, fill=PALE_TERRA, line=None)
add_text(slide, "剩余风险", 6.90, 1.82, 2.0, 0.28, size=10.5, color=TERRA, bold=True)
add_text(slide, "13.9%", 6.88, 2.10, 2.3, 0.72, size=34, color=TERRA, bold=True, font=FONT_NUM)
add_text(slide, "验证集死亡率", 6.92, 2.80, 2.3, 0.22, size=9.5, color=MUTED)
add_text(slide, "139 / 1000 局死亡；其中 89 局发生在到矿前（64%）",
         9.05, 2.20, 3.30, 0.74, size=12.3, color=INK, bold=True, line_spacing=1.08)

add_card(slide, 6.65, 4.00, 5.95, 2.14, accent=TERRA)
add_text(slide, "为什么还会在到矿前死亡？", 6.92, 4.14, 4.8, 0.28,
         size=10.5, color=TERRA, bold=True)
add_bullets(slide, [
    "计划在 day0 选定，途中不重新规划",
    "需求用固定 25% 余量近似，不随天气概率调整",
    "路径最多 2 个补给点；极端天气序列可能击穿预算",
    "目标函数只最大化均值，未显式约束尾部死亡",
], 6.92, 4.44, 5.25, 1.45, size=10.8, bullet=TERRA, gap=2.5, line_spacing=1.02)
add_text(slide, "初步归因，尚未逐类验证", 6.92, 5.82, 3.2, 0.22, size=8.8, color=MUTED)

add_card(slide, 0.75, 6.38, 11.83, 0.48, fill=DARK_CARD, line=DARK_LINE)
add_text(slide, "自由扩展抓到了最值钱的开局资源决策；下一步是把到矿前的风险压下去。",
         1.00, 6.50, 11.2, 0.25, size=11.6, color=SAND, bold=True)
add_footer(slide, 10)
slide.notes_slide.notes_text_frame.text = (
    "自由扩展为什么有效：94.5% 的计划买帐篷，89.9% 经绿洲，60.9% 经村庄，平均采矿 2.48 天。"
    "它同时改的是开局资源和路径，不是单独改矿上决策。"
    "但自由扩展仍有 13.9% 死亡率，139 个死亡里 89 个发生在到矿前。"
    "我们目前的初步解释是静态计划、25% 固定余量、路径候选限制和只优化均值；这些都还没有逐类归因。"
)

# =====================================================================
# Slide 11 — conclusion
# =====================================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide, DARK_BG)
add_header(slide, "11  /  结论", "三句话带走", dark=True)

conclusions = [
    ("01", "方法有效且快", "公开信息 → 天气信念 → 候选方案 → 蒙特卡洛评估；\n固定矿上决策约 0.3 ms/行动，自由 day0 规划约 74 ms/局。\n验证 1000 局、测试 500 局；失败局全部计入。", TEAL),
    ("02", "固定条件的瓶颈是资源", "死亡 49–52%；256→1024 仅让测试均分 +29.3；\nadaptive 与 fixed 总体相同。\n固定条件到矿 90.4%，但带金仅 33.8%。", ACCENT),
    ("03", "自由扩展打开结果空间", "验证均分 −2,813 → 6,325，死亡 52.0% → 13.9%，\n带金 33.0% → 78.2%；条件不同，不能当作同条件增益。\n最终测试 5,657.71，死亡 17.8%；条件仍不同。", TERRA),
]
for i, (num, heading, body, color) in enumerate(conclusions):
    x = 0.75 + i * 4.05
    add_card(slide, x, 1.65, 3.75, 3.20, fill=DARK_CARD, line=DARK_LINE)
    add_text(slide, num, x + 0.28, 1.82, 0.7, 0.42, size=24, color=color, bold=True, font=FONT_NUM)
    add_text(slide, heading, x + 0.28, 2.28, 3.2, 0.34, size=15.5, color=SAND, bold=True)
    add_text(slide, body, x + 0.28, 2.72, 3.15, 1.75, size=10.5, color=RGBColor(0xCF, 0xC7, 0xB5),
             line_spacing=1.10)

add_text(slide, "下一步", 0.78, 5.30, 1.0, 0.24, size=10.5, color=ACCENT, bold=True)
add_chip(slide, "分跨度天气误差", 1.78, 5.22, 2.25, 0.36, fill=DARK_CARD, color=SAND, size=9.8, line=DARK_LINE)
add_chip(slide, "动态重规划", 4.16, 5.22, 1.75, 0.36, fill=DARK_CARD, color=SAND, size=9.8, line=DARK_LINE)
add_chip(slide, "到矿前死亡归因", 6.04, 5.22, 2.25, 0.36, fill=DARK_CARD, color=SAND, size=9.8, line=DARK_LINE)
add_chip(slide, "隐藏矩阵 / 无指南针", 8.42, 5.22, 2.75, 0.36, fill=DARK_CARD, color=SAND, size=9.8, line=DARK_LINE)

add_text(slide, "先解决资源可行性，", 0.80, 6.00, 6.5, 0.50, size=21, color=SAND, bold=True)
add_text(slide, "再优化不确定性下的选择。", 0.80, 6.45, 7.8, 0.50, size=21, color=SAND, bold=True)

add_text(slide, "结果与代码：results/planning  ·  71 tests OK  ·  冻结提交 ca0c4cf",
         0.80, 7.05, 8.0, 0.22, size=9, color=RGBColor(0x7F, 0x94, 0x89))
add_text(slide, "Q & A", 11.20, 6.55, 0.95, 0.32, size=14, color=ACCENT, bold=True, font=FONT_NUM,
         align=PP_ALIGN.RIGHT)
add_text(slide, "11 / 11", 11.70, 7.10, 0.88, 0.22, size=9,
         color=RGBColor(0x7F, 0x94, 0x89), font=FONT_NUM, align=PP_ALIGN.RIGHT)

slide.notes_slide.notes_text_frame.text = (
    "最后三句话：第一，方法在公开信息下可行而且快；第二，固定条件受限于资源可行性，增加采样没有改变结论；"
    "第三，打开采购与路径后结果空间明显变化，但条件不同，且仍有 13.9% 的死亡、64% 的死亡在到矿前。"
    "下一步重点是分跨度天气误差、动态重规划、到矿前死亡归因，以及隐藏矩阵和无指南针扩展。"
)

prs.core_properties.title = "DesertGold Planning：不确定天气下的资源规划"
prs.core_properties.author = "DesertGold · Planning"
prs.core_properties.subject = "Planning 模块方法与结果"
prs.core_properties.comments = "11 页；固定条件与自由扩展条件分开报告。"

prs.save(OUT)
print("saved", OUT, "slides", len(prs.slides))
