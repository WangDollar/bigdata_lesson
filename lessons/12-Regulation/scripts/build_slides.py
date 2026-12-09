"""Build slides/regularization-validation-pbl.pptx with python-pptx.

Run from the lesson folder:  python scripts/build_slides.py
Needs python-pptx and matplotlib. Figures are drawn from the course data and written to .tmp/lesson12/slide-figures/.
"""
from pathlib import Path
import csv
import math
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Pt
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_experiments as rx  # noqa: E402  same data, split and models as the experiments

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / 'slides' / 'regularization-validation-pbl.pptx'
FIG = rx.ROOT / '.tmp' / 'lesson12' / 'slide-figures'
GOLUB = BASE.parent / '3. High-dimension' / 'data' / 'leukemia.csv'

FONT = 'Microsoft YaHei'
INK, MUTED, TEAL = '173D3D', '526969', '087C77'
PAPER, LINE, TINT = 'FAFBF8', 'D7E2DF', 'EAF3F1'
WARM, WARM_TINT, MINT = 'C0602A', 'F8EDE5', 'AFDCD0'
WHITE = 'FFFFFF'
L, W = 52, 856            # left margin and content width, in pt (slide is 960 x 540 pt)
FOOTER = '第 12 讲　过拟合的对抗：正则化与验证策略'

prs = Presentation()
prs.slide_width, prs.slide_height = Pt(960), Pt(540)
BLANK = prs.slide_layouts[6]


# --- drawing helpers (same style as lesson 11) ---------------------------------------
def rgb(h):
    return RGBColor.from_string(h)


def style_run(run, size, color, bold=False):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = rgb(color)
    rpr = run._r.get_or_add_rPr()
    rpr.set('lang', 'zh-CN')
    rpr.set('altLang', 'en-US')
    for tag in ('a:latin', 'a:ea', 'a:cs'):
        el = rpr.find(qn(tag))
        if el is None:
            el = etree.SubElement(rpr, qn(tag))
        el.set('typeface', FONT)


def fill_frame(tf, paras, size, color, bold=False, align=PP_ALIGN.LEFT, spacing=1.15, after=4):
    """paras: list of paragraphs; each is a str, or a list of (text, overrides) runs.
    A paragraph given as ('•', text) becomes a bullet item."""
    tf.word_wrap = True
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        p.space_after = Pt(after)
        bullet = isinstance(para, tuple) and para[0] == '•'
        if bullet:
            para = para[1]
            ppr = p._p.get_or_add_pPr()
            ppr.set('marL', str(Pt(size * 0.95)))
            ppr.set('indent', str(-Pt(size * 0.95)))
            etree.SubElement(ppr, qn('a:buChar')).set('char', '•')
        runs = [(para, {})] if isinstance(para, str) else para
        for txt, opt in runs:
            r = p.add_run()
            r.text = txt
            style_run(r, opt.get('size', size), opt.get('color', color), opt.get('bold', bold))


def text(slide, x, y, w, h, paras, size=18, color=INK, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, spacing=1.15, after=4):
    box = slide.shapes.add_textbox(Pt(x), Pt(y), Pt(w), Pt(h))
    tf = box.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    fill_frame(tf, paras if isinstance(paras, list) else [paras], size, color, bold, align, spacing, after)
    return box


def rect(slide, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE):
    s = slide.shapes.add_shape(shape, Pt(x), Pt(y), Pt(w), Pt(h))
    s.fill.solid()
    s.fill.fore_color.rgb = rgb(fill)
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(0.75)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = 0.06
    return s


def card(slide, x, y, w, h, paras, size=16, fill=TINT, color=INK, pad=14, anchor=MSO_ANCHOR.TOP):
    s = rect(slide, x, y, w, h, fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    tf = s.text_frame
    tf.margin_left = tf.margin_right = Pt(pad)
    tf.margin_top = tf.margin_bottom = Pt(pad * 0.8)
    tf.vertical_anchor = anchor
    fill_frame(tf, paras, size, color, spacing=1.2)
    return s


def line(slide, x1, y1, x2, y2, color=INK, width=1.25, arrow=False, dash=False):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Pt(x1), Pt(y1), Pt(x2), Pt(y2))
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(width)
    ln = c.line._get_or_add_ln()
    if dash:
        etree.SubElement(ln, qn('a:prstDash')).set('val', 'dash')
    if arrow:
        etree.SubElement(ln, qn('a:tailEnd')).set('type', 'triangle')
    return c


def curve(slide, fn, x0, y0, w, h, color, width=3, steps=60, dash=False):
    """Plot fn: [0,1] -> [0,1] inside the box (x0, y0, w, h); y=1 is the top."""
    pts = [(x0 + w * t / steps, y0 + h * (1 - fn(t / steps))) for t in range(steps + 1)]
    ff = slide.shapes.build_freeform(Pt(pts[0][0]), Pt(pts[0][1]), scale=1.0)
    ff.add_line_segments([(Pt(px), Pt(py)) for px, py in pts[1:]], close=False)
    s = ff.convert_to_shape()
    s.fill.background()
    s.line.color.rgb = rgb(color)
    s.line.width = Pt(width)
    if dash:
        etree.SubElement(s.line._get_or_add_ln(), qn('a:prstDash')).set('val', 'dash')
    s.shadow.inherit = False
    return s


def table(slide, rows, x, y, widths, row_h, size=15, header_fill=INK, first_col_bold=False, align=None):
    shape = slide.shapes.add_table(len(rows), len(rows[0]), Pt(x), Pt(y), Pt(sum(widths)), Pt(row_h * len(rows)))
    tbl = shape.table
    tbl_pr = shape._element.graphic.graphicData.tbl.tblPr
    tbl_pr.set('bandRow', '0')
    tbl_pr.set('firstRow', '0')
    for j, wd in enumerate(widths):
        tbl.columns[j].width = Pt(wd)
    for i, row in enumerate(rows):
        tbl.rows[i].height = Pt(row_h)
        for j, value in enumerate(row):
            cell = tbl.cell(i, j)
            cell.fill.solid()
            cell.fill.fore_color.rgb = rgb(header_fill if i == 0 else (PAPER if i % 2 else WHITE))
            cell.margin_left = cell.margin_right = Pt(8)
            cell.margin_top = cell.margin_bottom = Pt(4)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.paragraphs[0].text = ''
            head = i == 0
            fill_frame(tf, [value], size, WHITE if head else INK, bold=head or (first_col_bold and j == 0),
                       align=(align[j] if align else PP_ALIGN.LEFT), spacing=1.05, after=0)
            tc_pr = cell._tc.get_or_add_tcPr()
            for side in ('a:lnL', 'a:lnR', 'a:lnT', 'a:lnB'):
                ln = etree.SubElement(tc_pr, qn(side))
                ln.set('w', str(Pt(0.75)))
                sf = etree.SubElement(ln, qn('a:solidFill'))
                etree.SubElement(sf, qn('a:srgbClr')).set('val', LINE)
            fill_el = tc_pr.find(qn('a:solidFill'))      # schema order: borders before the cell fill
            if fill_el is not None:
                tc_pr.remove(fill_el)
                tc_pr.append(fill_el)
    return shape


def new_slide(tag, title, notes=''):
    s = prs.slides.add_slide(BLANK)
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = rgb(PAPER)
    text(s, L, 30, W, 20, tag, 14, TEAL, bold=True)
    text(s, L, 52, W, 46, title, 28, INK, bold=True)
    text(s, L, 508, 600, 16, FOOTER, 11, MUTED)
    text(s, 860, 508, 48, 16, f'{len(prs.slides):02d}', 11, MUTED, align=PP_ALIGN.RIGHT)
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def labelled(label, body):
    return [(label + '　', {'bold': True, 'color': TEAL}), (body, {})]


def keywords(slide, words, y=470):
    text(slide, L, y, W, 20, '自学关键词：' + words, 13, MUTED)


def box_height(body, width, size):
    units = sum(1.0 if ord(ch) > 0x2E80 else 0.55 for ch in body)
    lines = math.ceil(units * size / (width - 6))
    return max(72, 34 + lines * size * 1.55)


def task(tag, title, experiment, do, answer, extra='', notes=''):
    """Inquiry slide: the same frame for every question, so students can scan it."""
    s = new_slide(tag, title, notes)
    rows = [('实验', experiment), ('你要做', do), ('要回答', answer)]
    y = 118
    for label, body in rows:
        h = box_height(body, W - 138, 18)
        rect(s, L, y, W, h, TINT if label != '要回答' else WARM_TINT, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        text(s, L + 18, y + 16, 90, 24, label, 18, TEAL if label != '要回答' else WARM, bold=True)
        text(s, L + 118, y + 15, W - 138, h - 24, body, 18, INK, spacing=1.25)
        y += h + 14
    if extra:
        text(s, L, y + 4, W, 40, extra, 15, MUTED, spacing=1.2)
    return s


def fold_row(slide, x, y, k, highlight, w=46, h=24, gap=4, fill=TINT, hi=WARM, label=None):
    for j in range(k):
        rect(slide, x + j * (w + gap), y, w, h, hi if j == highlight else fill)
    if label:
        text(slide, x + j * (w + gap) + w + 8, y + 3, 84, 20, label, 13, MUTED)


# --- figures and numbers computed from the data ------------------------------------------
plt.rcParams.update({'font.sans-serif': [FONT], 'axes.unicode_minus': False, 'font.size': 11})
FIG.mkdir(parents=True, exist_ok=True)
C_INK, C_TEAL, C_WARM, C_GREY = '#173D3D', '#087C77', '#C0602A', '#B9C6C3'


def geometry_figure():
    """L1 diamond vs L2 disc with the same loss contours (2 coefficients)."""
    centre, A = np.array([1.6, 0.5]), np.array([[1.0, 0.6], [0.6, 1.0]])
    loss = lambda w: np.einsum('...i,ij,...j->...', w - centre, A, w - centre)
    t = np.linspace(0, 2 * np.pi, 4000)
    borders = {'L1': np.c_[np.cos(t), np.sin(t)] / (np.abs(np.cos(t)) + np.abs(np.sin(t)))[:, None],
               'L2': np.c_[np.cos(t), np.sin(t)]}
    g = np.linspace(-1.6, 2.6, 400)
    G = np.stack(np.meshgrid(g, g), -1)
    fig, axes = plt.subplots(1, 2, figsize=(6.0, 3.0), dpi=220)
    notes = {'L1': (r'$w_2 = 0$', (1.25, -1.05)), 'L2': ('两个系数都不为 0', (-0.2, -1.25))}
    for ax, (name, border) in zip(axes, borders.items()):
        best = border[np.argmin(loss(border))]
        ax.fill(border[:, 0], border[:, 1], color='#DCEBE7', zorder=1)
        ax.plot(border[:, 0], border[:, 1], color=C_TEAL, lw=1.6, zorder=2)
        levels = loss(best) * np.array([1.0, 1.9, 3.2])
        ax.contour(G[..., 0], G[..., 1], loss(G), levels=levels, colors=C_WARM, linewidths=1.2, zorder=3)
        ax.plot(*centre, 'o', color=C_WARM, ms=4, zorder=4)
        ax.text(centre[0] + 0.08, centre[1] + 0.12, '不加惩罚\n时的解', fontsize=10, color=C_WARM, zorder=6)
        ax.plot(*best, 'o', color=C_INK, ms=7, zorder=5)
        note, where = notes[name]
        ax.annotate(note, best, where, fontsize=12, color=C_INK, fontweight='bold', zorder=6,
                    arrowprops=dict(arrowstyle='->', color=C_INK, lw=1.0))
        ax.axhline(0, color='#7A8C89', lw=0.8, zorder=0)
        ax.axvline(0, color='#7A8C89', lw=0.8, zorder=0)
        ax.set(xlim=(-1.3, 3.0), ylim=(-1.5, 1.9), aspect='equal', xticks=[], yticks=[])
        ax.set_title({'L1': 'L1：菱形有尖角', 'L2': 'L2：圆形没有尖角'}[name], color=C_INK, fontsize=14)
        ax.text(2.95, -0.12, r'$w_1$', ha='right', va='top', color='#526969', fontsize=12)
        ax.text(0.08, 1.88, r'$w_2$', va='top', color='#526969', fontsize=12)
        for side in ax.spines.values():
            side.set_visible(False)
    fig.tight_layout()
    path = FIG / 'l1-l2-geometry.png'
    fig.savefig(path, facecolor='#FAFBF8')
    plt.close(fig)
    return path


def path_figure():
    """Coefficient paths on the E1 training split (WDBC, 341 cases)."""
    X, y, features = rx.load_wdbc()
    train, validation, _, _ = rx.split_wdbc(y)
    cs = np.logspace(-3, 1, 25)
    coefs = {kind: np.array([rx.model(kind, c).fit(X[train], y[train])[-1].coef_[0] for c in cs])
             for kind in ('L1', 'L2')}
    order = np.argsort(-np.abs(coefs['L1'][-1]))
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 2.7), dpi=220, sharey=True)
    for ax, kind in zip(axes, ('L1', 'L2')):
        for j in range(len(features)):
            ax.plot(cs, coefs[kind][:, j], color=C_GREY, lw=0.9)
        for j, col in zip(order[:2], (C_TEAL, C_WARM)):
            ax.plot(cs, coefs[kind][:, j], color=col, lw=2.0, label=features[j])
        ax.axvline(1.0, color=C_INK, lw=0.8, ls='--')
        ax.set_xscale('log')
        ax.set_title({'L1': 'L1：系数一个个“进入”模型', 'L2': 'L2：全部系数一起变大'}[kind], color=C_INK, fontsize=12)
        ax.set_xlabel('C（越往右，惩罚越弱）', color='#526969')
        ax.text(1.12, 0.97, 'C = 1', fontsize=9, color=C_INK, transform=ax.get_xaxis_transform(), va='top')
        for side in ('top', 'right'):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel('标准化后的系数', color='#526969')
    axes[0].legend(loc='lower left', fontsize=9, frameon=False)
    fig.tight_layout()
    out = FIG / 'wdbc-regularization-path.png'
    fig.savefig(out, facecolor='#FAFBF8')
    plt.close(fig)
    rows = {(r['model'], r['C']): r for r in path_rows(X, y, train, validation)}
    return out, rows


def path_rows(X, y, train, validation):
    from sklearn.metrics import roc_auc_score
    rows = []
    for kind in ('L1', 'L2'):
        for c in rx.PATH_C:
            fitted = rx.model(kind, c).fit(X[train], y[train])
            rows.append(dict(model=kind, C=c, nonzero=int((np.abs(fitted[-1].coef_) > 1e-6).sum()),
                             train_auc=roc_auc_score(y[train], fitted.predict_proba(X[train])[:, 1]),
                             validation_auc=roc_auc_score(y[validation], fitted.predict_proba(X[validation])[:, 1])))
    return rows


def golub_stability(n_boot=50, c=0.1):
    """How often each probe is selected by L1 logistic regression across bootstrap refits."""
    with GOLUB.open(newline='', encoding='utf-8-sig') as file:
        reader = csv.reader(file)
        header = next(reader)
        rows = list(reader)
    X = np.array([[float(v) for v in r[3:]] for r in rows])
    y = np.array([int(r[2] == 'AML') for r in rows])
    rng = np.random.default_rng(0)
    counts, sizes = np.zeros(X.shape[1]), []
    for _ in range(n_boot):
        idx = rng.integers(0, len(y), len(y))
        m = make_pipeline(StandardScaler(), LogisticRegression(C=c, l1_ratio=1.0, solver='liblinear', max_iter=5000, random_state=0))
        chosen = m.fit(X[idx], y[idx])[-1].coef_[0] != 0
        counts += chosen
        sizes.append(int(chosen.sum()))
    return dict(n=len(y), p=X.shape[1], boots=n_boot, c=c, lo=min(sizes), hi=max(sizes),
                distinct=int((counts > 0).sum()), stable=int((counts >= 0.8 * n_boot).sum()))


print('computing figures ...', flush=True)
GEOMETRY = geometry_figure()
PATH_FIG, PATH = path_figure()
GOLUB_STAB = golub_stability()
print('golub stability:', GOLUB_STAB, flush=True)
l1 = lambda c: PATH[('L1', c)]


# 01 cover --------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
s.background.fill.solid()
s.background.fill.fore_color.rgb = rgb(INK)
text(s, 60, 80, 820, 26, '生物医学数据科学　第 12 讲', 18, MINT)
text(s, 60, 150, 840, 150, ['如何让模型', '更稳健、更可信？'], 46, WHITE, bold=True, spacing=1.1)
text(s, 60, 330, 840, 34, '过拟合的对抗：正则化与验证策略', 26, MINT, bold=True)
text(s, 60, 378, 840, 30, '先自学概念，再预测、做对照实验，用证据回答问题', 18, 'D6E8E3')
s.notes_slide.notes_text_frame.text = (
    '对应课程大纲第 10b 讲。课堂启动约 20 分钟：重点讲概念页（第 5–9、12、13、15、16、18 页）和小结页，'
    '探究页只需说明每个实验在比较什么。先让学生在第 2 页写下初步判断。')

# 02 opening problem + 3W -----------------------------------------------------------------
s = new_slide('导入', '内部 AUC 很高，模型能拿到另一家医院用吗？',
              '情境为教学假设。先给学生 2–3 分钟独立写判断，再请两人分享。课程结束时回到这一页修订。')
text(s, L, 116, W, 56, ['一个小样本组学项目要预测新患者的结局。',
                        '团队在自己的数据上得到很高的 AUC，准备到另一家医院试用。'], 19, INK, spacing=1.25)
rows3w = [('我已知道什么', '这个分数来自哪批数据？它衡量的是什么？'),
          ('我还缺什么', '调参用过哪些数据？换一批患者，分数还会稳定吗？'),
          ('下一步做什么', '比较正则化前后的模型；画出模型开发与评价的数据流程。')]
y = 196
for head, body in rows3w:
    rect(s, L, y, W, 66, TINT, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, L + 20, y + 20, 150, 26, head, 19, TEAL, bold=True)
    text(s, L + 180, y + 21, W - 200, 26, body, 18, INK)
    y += 78
text(s, L, 436, W, 26, '先写下你的判断和理由，课程结束时回到这一页修订。', 17, WARM, bold=True)

# 03 the four questions -----------------------------------------------------------------------
s = new_slide('导入', '本课要回答的四个问题',
              '对应课程大纲第 10b 讲的核心问题。第 11 讲学会“识别”过拟合和虚高的分数；本讲学“对抗”：'
              '用正则化限制模型复杂度，并用可信的流程评价模型。')
qs = [('01', '什么是正则化？它怎样减轻过拟合？', '在损失上加惩罚；你学过的模型里其实都有类似的“复杂度旋钮”'),
      ('02', 'L1 和 L2 有什么区别？什么时候用哪个？', '稀疏与收缩，Elastic Net，选出的特征稳不稳定'),
      ('03', '正则化强度怎么选？选完又怎么评价？', '用交叉验证选 C；用嵌套交叉验证评价整个调参流程'),
      ('04', '模型能用到新医院吗？要报告哪些证据？', '区分度、阈值表现、校准、不确定性；外部验证')]
y = 114
for num, head, sub in qs:
    rect(s, L, y, W, 78, TINT, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, L + 24, y + 14, 70, 50, num, 32, TEAL, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(s, L + 104, y + 12, W - 128, 28, head, 20, INK, bold=True)
    text(s, L + 104, y + 44, W - 128, 24, sub, 15, MUTED)
    y += 88
text(s, L, 470, W, 24, [labelled('学习方式', '自学概念 → 写下预测 → 运行实验 → 用结果解释概念 → 翻转课堂讲解')], 15)

# 04 data -----------------------------------------------------------------------------------
s = new_slide('导入', '本课数据：默认 WDBC，也可以换成 Golub 或自己的数据',
              'WDBC 信号很强，各模型 AUC 都在 0.98 以上。所以在 WDBC 上主要看系数、选择流程和概率的变化，'
              '而不是比谁的 AUC 更高。Golub 是 p≫n 的表达数据，更接近第 2 页的情境。')
cols = [('默认', 'WDBC 乳腺肿块细针穿刺',
         [('•', '569 条记录，30 个连续特征'), ('•', '恶性 212 / 良性 357'), ('•', '第 10、11 课用过'),
          ('•', '分层划分：训练 341 / 验证 114 / 锁定测试 114')]),
        ('备选', 'Golub 白血病表达谱',
         [('•', '72 份样本 × 7129 个探针'), ('•', 'ALL 47 / AML 25'), ('•', '第 3、4、6 课用过'),
          ('•', '典型的 p≫n，适合看 L1 选出了哪些基因')]),
        ('自选', '你感兴趣的数据',
         [('•', '有二分类结局的表格数据均可'), ('•', '先说清一行代表什么、按什么单位划分'),
          ('•', '用同样的问题完成本课任务')])]
cw, gap = 272, 20
for i, (tag, head, items) in enumerate(cols):
    x = L + i * (cw + gap)
    rect(s, x, 118, cw, 300, TINT if i != 2 else WARM_TINT, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, x + 18, 136, cw - 36, 22, tag, 15, TEAL if i != 2 else WARM, bold=True)
    text(s, x + 18, 162, cw - 36, 30, head, 19, INK, bold=True, spacing=1.1)
    text(s, x + 18, 206, cw - 36, 200, items, 16, INK, spacing=1.2, after=8)
text(s, L, 438, W, 40, ['WDBC：11. Over-fitting/data/wdbc.csv　　Golub：3. High-dimension/data/leukemia.csv'], 14, MUTED)

# 05 concept 1: three ways to fight over-fitting -------------------------------------------------
s = new_slide('概念 1 · 对抗过拟合', '三类办法：改数据、限模型、严评价',
              '第 11 讲的“识别”对应第三列。本讲的新内容是第二列的正则化，以及第三列的嵌套交叉验证和外部验证。'
              '第二列提醒学生：前几课调过的超参数很多就是在控制复杂度。')
cols = [('改善数据', TINT, TEAL,
         [('•', '增加有代表性的样本'), ('•', '去掉无关特征，或在训练折内做特征选择'), ('•', '数据增强只用于训练部分')]),
        ('限制模型复杂度', WARM_TINT, WARM,
         [('•', [('逻辑回归：L1 / L2 惩罚（本讲）', {'bold': True})]),
          ('•', 'SVM：C 越小，间隔越宽、允许更多违例（第 9 课）'),
          ('•', '决策树、随机森林：限制深度、叶节点最少样本数（第 10 课）'),
          ('•', 'Boosting：小学习率、早停（第 10 课）'),
          ('•', '神经网络：早停、dropout（了解即可）')]),
        ('可信地评价', TINT, TEAL,
         [('•', '交叉验证选参数'), ('•', '嵌套交叉验证评价整个调参流程'), ('•', '锁定测试集只用一次'), ('•', '外部验证')])]
widths = [250, 336, 250]
x = L
for (head, fill, hc, items), cw in zip(cols, widths):
    rect(s, x, 116, cw, 316, fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, x + 18, 132, cw - 36, 26, head, 19, hc, bold=True)
    text(s, x + 18, 172, cw - 36, 250, items, 15, INK, spacing=1.2, after=9)
    x += cw + 10
text(s, L, 444, W, 22, '前两类让模型本身更稳健；第三类不改变模型，决定我们能在多大程度上相信它的分数。', 15, INK)
keywords(s, 'regularization；model complexity；hyperparameter；early stopping')

# 06 concept 2: penalised logistic regression ---------------------------------------------------
s = new_slide('概念 2 · 正则化', '正则化：除了拟合误差，再给“大系数”记一笔代价',
              '公式是教学写法；scikit-learn 的具体损失归一化以文档为准：'
              'https://scikit-learn.org/stable/modules/linear_model.html#logistic-regression 。'
              '标准化的要点：惩罚把所有系数放在一起比较大小，只有特征尺度一致，这种比较才公平。')
text(s, L, 114, 470, 300,
     [labelled('是什么', '训练时最小化“逻辑回归损失 + λ × 惩罚项”。系数越大，惩罚越大；只有确实有助于拟合的特征才能拿到大系数。'),
      labelled('为什么有用', '系数小，预测就不会被个别训练样本或噪声特征牵着走：用一点偏差换更小的方差（第 10、11 课的偏差–方差）。'),
      labelled('核心要点', 'λ 越大惩罚越强，太强会欠拟合。scikit-learn 用 C = 1/λ：C 越小，正则化越强。')],
     16, spacing=1.3, after=14)
rect(s, 548, 118, 360, 74, INK, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
text(s, 548, 118, 360, 74, '损失 ＋ λ × 惩罚项', 26, WHITE, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
for i, (head, body, fill, hc) in enumerate([('λ 大（C 小）', '系数小、模型简单\n惩罚过强 → 欠拟合', TINT, TEAL),
                                            ('λ 小（C 大）', '接近不加惩罚\n惩罚过弱 → 过拟合', WARM_TINT, WARM)]):
    x = 548 + i * 184
    rect(s, x, 206, 176, 96, fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, x + 14, 218, 148, 22, head, 16, hc, bold=True)
    text(s, x + 14, 246, 148, 50, body.split('\n'), 14, INK, spacing=1.15, after=2)
card(s, 548, 316, 360, 110,
     [[('先标准化，再加惩罚　', {'bold': True, 'color': WARM})],
      '同一个特征用毫米或微米记录，系数相差 1000 倍，受到的惩罚完全不同。标准化仍只在训练部分 fit。'],
     14, fill=WARM_TINT, pad=12)
keywords(s, 'penalized logistic regression；shrinkage；bias–variance trade-off；StandardScaler', 446)

# 07 concept 3: L1, L2, Elastic Net --------------------------------------------------------------
s = new_slide('概念 3 · L1、L2 与 Elastic Net', 'L1 把一部分系数压成 0，L2 把所有系数一起缩小',
              '右图是只有两个系数时的示意：把惩罚看成“系数只能待在浅绿色区域里”，椭圆是损失的等高线，'
              '答案是区域内损失最小的点，也就是椭圆最先碰到区域的位置。菱形的尖角在坐标轴上，最先碰到的常是尖角，于是一个系数恰好为 0；'
              '圆形没有尖角，两个系数通常都不为 0。Elastic Net 中 α 在 0 和 1 之间，对应 scikit-learn 的 l1_ratio。')
rows = [['惩罚', '惩罚项', '系数的变化'],
        ['L1（Lasso）', 'Σ |wⱼ|', '一部分系数恰好为 0，模型变“稀疏”，相当于顺便选了特征'],
        ['L2（Ridge）', 'Σ wⱼ²', '所有系数一起缩小，但通常都不为 0'],
        ['Elastic Net', 'α·L1 ＋ (1−α)·L2', '兼有稀疏与收缩，相关特征倾向于一起保留']]
table(s, rows, L, 116, [112, 128, 196], 66, size=14, first_col_bold=True)
s.shapes.add_picture(str(GEOMETRY), Pt(500), Pt(108), width=Pt(408))
text(s, 500, 318, 408, 120, ['示意：浅绿色区域是惩罚允许的系数范围，橙色椭圆是损失的等高线。',
                             '菱形的尖角落在坐标轴上，椭圆最先碰到的往往是尖角，所以一个系数正好是 0。'],
     14, INK, spacing=1.3, after=6)
keywords(s, 'lasso；ridge regression；elastic net；sparsity', 446)

# 08 concept 3: which one to use + L1 instability -------------------------------------------------
st = GOLUB_STAB
s = new_slide('概念 3 · 怎么选', '用 L1、L2 还是 Elastic Net：先想清楚你要什么',
              f'Golub 计算：标准化 + L1 逻辑回归（C = {st["c"]}，liblinear），对 {st["n"]} 份样本做 {st["boots"]} 次 bootstrap 重拟合，'
              f'每次选中 {st["lo"]}–{st["hi"]} 个探针，合计 {st["distinct"]} 个不同探针，只有 {st["stable"]} 个在 80% 以上的拟合中都被选中。'
              '数字由 scripts/build_slides.py 生成。原因：表达谱里大量探针高度相关，L1 在相关特征之间几乎是随机挑一个。')
rows = [['你的目标', '常用选择', '原因'],
        ['得到一份短的特征清单（候选标志物）', 'L1 或 Elastic Net', '不重要的系数直接为 0'],
        ['只关心预测，很多弱信号、特征彼此相关', 'L2', '保留全部特征，相关特征一起缩小，系数稳定'],
        ['相关特征成组出现（如同一通路的基因）', 'Elastic Net', '相关特征倾向于一起入选或一起剔除']]
table(s, rows, L, 114, [330, 170, 356], 46, size=15, first_col_bold=False)
card(s, L, 316, W, 132,
     [[('L1 选出的特征并不稳定　', {'bold': True, 'color': WARM})],
      f'Golub 白血病数据（{st["n"]} × {st["p"]}）：L1 逻辑回归做 {st["boots"]} 次 bootstrap 重拟合，每次选中 {st["lo"]}–{st["hi"]} 个探针，'
      f'合计 {st["distinct"]} 个不同探针，只有 {st["stable"]} 个在 80% 以上的拟合中都被选中。',
      [('“被 L1 选中”不等于“关键基因”。报告前，先看换一批样本它还在不在。', {'bold': True})]],
     16, fill=WARM_TINT, pad=16)
keywords(s, 'feature selection stability；stability selection；multicollinearity', 466)

# 09 concept 4: regularization path ----------------------------------------------------------------
s = new_slide('概念 4 · 正则化强度', '调节 C：从“全部系数为 0”到“几乎不惩罚”',
              '图由 scripts/build_slides.py 在 E1 的训练集（341 例）上拟合生成，C 从 0.001 到 10；灰线是 30 个特征，彩色是 C = 10 时 L1 系数绝对值最大的两个。'
              f'对应数字（E1-path.csv）：L1 在 C ≤ 0.003 时没有非零系数，验证 AUC 0.50；C = 1 时 {l1(1.0)["nonzero"]} 个；'
              f'C = 100 时 {l1(100.0)["nonzero"]} 个，训练 AUC {l1(100.0)["train_auc"]:.3f}。L2 在整个范围内验证 AUC 都在 0.98 以上。')
s.shapes.add_picture(str(PATH_FIG), Pt(L), Pt(106), width=Pt(W))
pic_bottom = 106 + W * 2.7 / 8.6
items = [labelled('C 很小', f'L1 把所有系数压成 0，模型只会给每个人同一个概率（验证 AUC {l1(0.001)["validation_auc"]:.2f}）：欠拟合。'),
         labelled('C 增大', f'特征一个个进入 L1 模型（C = 1 时 {l1(1.0)["nonzero"]} 个）；L2 的系数一直都不为 0，只是整体变大。'),
         labelled('C 很大', '接近不加惩罚，训练 AUC 接近 1，容易过拟合。哪个 C 最好，要用验证数据挑。')]
text(s, L, pic_bottom + 6, W, 110, items, 15, spacing=1.2, after=4)
keywords(s, 'regularization path；hyperparameter tuning', 478)

# 10 Q1 ---------------------------------------------------------------------------------------------
task('探究 Q1 · 实验 E1', 'Q1　L1 和 L2 改变了什么？',
     'WDBC，同一划分、同一标准化流程的逻辑回归：近似无惩罚、L1、L2、Elastic Net（后三者 C = 1）。另外让 L1、L2 的 C 从 0.001 变到 100。',
     '先预测哪些模型会出现零系数、哪些系数整体变小；再比较非零系数数、平均 |系数| 和锁定测试集指标，画出非零系数数和验证 AUC 随 C 的变化。',
     'L1 和 L2 的系数结构有什么不同？系数变少后，测试表现变差了吗？近似无惩罚模型的系数为什么特别大？',
     '可选：换 Golub 数据，或对训练集做 bootstrap 重拟合，看 L1 每次选中的特征是否相同。',
     notes='参考数字见下一页和 teacher-reference.md。近似无惩罚模型的平均 |系数| 为 21.8：WDBC 训练集几乎可以完全分开，'
           '不加惩罚时系数会一直变大，把训练样本的概率推向 0 和 1。')

# 11 Q1 results (in-class exercise) ------------------------------------------------------------------
s = new_slide('探究 Q1 · 课堂练习结果', '结果：L1 只保留约一半特征，AUC 几乎不变',
              '来源为 scripts/run_experiments.py 默认运行的 E1-comparison.csv（split=locked_test），训练 341、锁定测试 114，阈值 0.5。'
              '追问：L1 与 L2 敏感度的差别对应几个病例？AUC 差 0.001 能说明哪个模型更好吗？')
rows = [['模型', '非零系数', '平均 |系数|', '测试 AUC', '敏感度', '特异度'],
        ['近似无惩罚', '30', '21.812', '0.9828', '0.952', '0.972'],
        ['L1', '14', '0.409', '0.9960', '0.929', '0.986'],
        ['L2', '30', '0.548', '0.9954', '0.952', '0.986'],
        ['Elastic Net', '25', '0.472', '0.9967', '0.952', '0.986']]
CENTER = PP_ALIGN.CENTER
table(s, rows, L, 118, [196, 132, 132, 132, 132, 132], 48, size=16, first_col_bold=True,
      align=[PP_ALIGN.LEFT] + [CENTER] * 5)
text(s, L, 374, W, 24, '锁定测试集 114 例，其中恶性 42 例；敏感度和特异度用 0.5 阈值。', 15, MUTED)
text(s, L, 416, W, 50, ['哪项结果支持你的预测？L1 与 L2 的敏感度差别对应几个病例？',
                        'AUC 相差 0.001，能说明哪个模型更好吗？'], 17, WARM, bold=True, spacing=1.25)

# 12 concept 5: choosing C with k-fold CV -------------------------------------------------------------
s = new_slide('概念 5 · 交叉验证选 C', '在开发集内部用 k 折交叉验证选 C',
              '复习第 11 讲：训练集拟合，验证集挑选，测试集最后只用一次。图中每一行是一轮：橙色是这一轮的验证折。'
              '同一组划分用于比较所有候选，比较才公平。类别少时检查每折的阳性数；有重复采样时按患者分组。')
text(s, L, 112, W, 26, '复习第 11 讲：训练集拟合，验证集挑选，测试集最后只用一次。数据少时，用 k 折交叉验证代替单独的验证集。', 16, INK)
text(s, L, 152, 300, 20, '开发集（锁定测试集不参与）', 14, MUTED, bold=True)
for r in range(5):
    fold_row(s, L, 178 + r * 32, 5, r, label=f'第 {r + 1} 轮')
rect(s, L, 346, 16, 12, TINT, line=LINE)
text(s, L + 22, 343, 60, 18, '训练折', 13, MUTED)
rect(s, L + 90, 346, 16, 12, WARM)
text(s, L + 112, 343, 60, 18, '验证折', 13, MUTED)
steps = ['对每个候选（L1 / L2 × 若干 C），在每轮的训练折上拟合“标准化 + 模型”',
         '在这一轮的验证折上打分',
         '5 轮取平均，选平均分最高的候选',
         '用选中的配置在整个开发集上重新拟合，得到最终模型']
y = 154
for i, st_ in enumerate(steps, 1):
    rect(s, 420, y, 30, 30, TEAL, shape=MSO_SHAPE.OVAL)
    text(s, 420, y, 30, 30, str(i), 15, WHITE, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 462, y + 3, 446, 44, st_, 16, INK, spacing=1.15)
    y += 52
card(s, L, 388, W, 62,
     [[('注意　', {'bold': True, 'color': WARM}),
       ('第 3 步选出的“最高平均分”是在比较中胜出的分数，偏乐观（第 11 讲 E6）。要评价“选 C + 建模”整个流程，见下一页。', {})]],
     15, fill=WARM_TINT, pad=12, anchor=MSO_ANCHOR.MIDDLE)
keywords(s, 'k-fold cross-validation；GridSearchCV；Pipeline', 468)

# 13 concept 6: nested CV ------------------------------------------------------------------------------
s = new_slide('概念 6 · 嵌套交叉验证', '嵌套交叉验证：把“选 C”也放进被评价的流程',
              'https://scikit-learn.org/stable/auto_examples/model_selection/plot_nested_cross_validation_iris.html 。'
              '本课 E2 用外层 5 折、内层 4 折；折数按样本量、阳性数和分组数调整。'
              '在 WDBC 上两种估计可能非常接近：信号强、候选少时，挑选带来的乐观偏差也小；样本越少、候选越多、信号越弱，差距越大。')
text(s, L, 110, 260, 20, '外层（评价）：第 1 轮', 15, TEAL, bold=True)
fold_row(s, L, 136, 5, 4, w=50, h=28, label='外层测试折')
# bracket from the outer training part down to the inner loop
line(s, L, 172, L + 4 * 54 - 4, 172, MUTED, 1)
line(s, L + 106, 172, L + 106, 196, MUTED, 1.25, arrow=True)
text(s, L, 200, 300, 20, '内层（挑选）：只用外层训练部分', 15, WARM, bold=True)
for r in range(4):
    fold_row(s, L, 226 + r * 28, 4, r, w=50, h=22, fill='F1F5F4', hi=TEAL)
text(s, L, 344, 330, 40, '内层 4 折交叉验证选出 C，再用它在外层训练部分重新拟合，给外层测试折打分。', 14, INK, spacing=1.2)
text(s, 430, 112, 478, 300,
     [labelled('是什么', '外层负责评价，内层负责挑选。每个外层训练部分各自独立做一次完整的调参。'),
      labelled('为什么', '外层测试折从没参与挑选，它的分数才是“这套调参流程”在新数据上的表现估计。'),
      labelled('核心要点', '各外层折选到的 C 可能不同，这很正常：被评价的是流程，不是某一个 C。'
               '最终模型用全部开发集再调一次参并拟合；报告外层各折分数及其均值。')],
     16, spacing=1.3, after=14)
card(s, L, 392, W, 58,
     [[('一句话　', {'bold': True, 'color': TEAL}), ('普通交叉验证的分数用来“选”，嵌套交叉验证的外层分数用来“评”。', {})]],
     16, pad=12, anchor=MSO_ANCHOR.MIDDLE)
keywords(s, 'nested cross-validation；hyperparameter tuning；optimistic bias', 468)

# 14 Q2 ---------------------------------------------------------------------------------------------------
task('探究 Q2 · 实验 E2', 'Q2　怎样选 C，又怎样评价这个选择？',
     'WDBC 开发集 455 例。候选：L1 / L2 / Elastic Net × C = 0.01、0.1、1、10。普通五折交叉验证挑选候选；嵌套交叉验证（外层 5 折、内层 4 折）评价整个调参流程。',
     '画出各惩罚类型的平均 AUC 随 C 的变化，记下被选中的配置；列出每个外层折选到的配置和外层 AUC，算出均值和标准差；画一个外层折的流程图。',
     '哪个分数用于选择，哪个用于评价？两种均值差多少？为什么在这份数据上差得多或少？',
     '可选：用 --c-grid 换一组候选，看被选中的配置和两种均值怎样变化。',
     notes='参考：普通五折选到 L2、C = 1，平均 AUC 0.9958（折间 SD 0.0052）；嵌套交叉验证外层均值 0.9916（SD 0.0057），'
           '五个外层折选到的配置不完全相同。WDBC 信号强、候选只有 12 个，乐观偏差很小。')

# 15 concept 7: what to report ------------------------------------------------------------------------------
s = new_slide('概念 7 · 报告什么', '医学预测模型要报告四类证据，不只是一个 AUC',
              '参考 Riley 等，BMJ 2024，doi:10.1136/bmj-2023-074820（临床预测模型的评价）。'
              '例子来自 E3：固定 L2 模型在锁定测试集上，测试样本与预测成对重采样 2,000 次，百分位区间。'
              '只有 42 个恶性病例，敏感度区间很难窄。')
rows = [['证据', '回答什么问题', '怎么报告'],
        ['区分度', '能不能把患者和非患者排对顺序？', 'AUC 及其置信区间'],
        ['阈值表现', '用某个切点做决定时，错多少？', '写明阈值；敏感度、特异度带分子分母'],
        ['校准', '预测 30% 的人，是不是约 30% 发病？', '校准曲线；Brier 分数'],
        ['不确定性', '换一批患者，数字会差多少？', 'bootstrap 置信区间（第 10 课）']]
table(s, rows, L, 112, [120, 380, 356], 44, size=15, first_col_bold=True)
card(s, L, 346, W, 96,
     [[('报告示例　', {'bold': True, 'color': TEAL}), ('锁定测试集 114 例（恶性 42），L2 模型，阈值 0.5：', {})],
      '敏感度 40/42 = 0.952（95% 区间 0.875–1.000），特异度 71/72 = 0.986（0.952–1.000），AUC 0.995（0.985–1.000）。'],
     15, pad=14)
text(s, L, 452, W, 20, '交叉验证的折间标准差描述各折之间的波动，不等于置信区间。', 14, MUTED)
keywords(s, 'discrimination；calibration；sensitivity / specificity；bootstrap confidence interval', 476)

# 16 concept 7: calibration ------------------------------------------------------------------------------------
s = new_slide('概念 7 · 校准', 'AUC 高，不代表概率准：校准',
              '左图是示意，不是实测。AUC 只看排序：把所有概率按同一个单调方式变大或变小，AUC 不变，校准却变了。'
              '正则化与校准的关系在 E3 中用 WDBC 实测：近似无惩罚、C = 1、C = 0.01 三个模型 AUC 都在 0.98 以上，校准差别很大。')
ox, oy, pw, ph = 104, 120, 270, 236
rect(s, ox, oy, pw, ph, WHITE, line=LINE)
curve(s, lambda t: t, ox, oy, pw, ph, MUTED, width=1.5, dash=True)
curve(s, lambda t: 0.5 + (t - 0.5) * 0.55, ox, oy, pw, ph, WARM, width=3)
curve(s, lambda t: 1 / (1 + math.exp(-9 * (t - 0.5))), ox, oy, pw, ph, TEAL, width=3)
text(s, ox, oy + ph + 6, pw, 20, '预测概率 →', 13, MUTED, align=PP_ALIGN.CENTER)
text(s, ox - 52, oy + ph / 2 - 24, 46, 48, ['实际', '发生率'], 13, MUTED, spacing=1.0, after=0, align=PP_ALIGN.RIGHT)
for k, (name, col, dashed) in enumerate([('完美校准（对角线）', MUTED, True), ('过度自信：概率过于极端', WARM, False),
                                         ('过度保守：概率挤向中间', TEAL, False)]):
    yy = oy + ph + 36 + k * 22
    line(s, ox - 40, yy + 9, ox - 12, yy + 9, col, 2.5, dash=dashed)
    text(s, ox - 4, yy, 280, 20, name, 13, col, bold=True)
text(s, 430, 116, 478, 330,
     [labelled('是什么', '把预测概率相近的病例分成一组，比较组内的平均预测概率和实际发生率。点落在对角线上，就是校准好。'),
      labelled('为什么重要', '医生和患者用的是“风险 30%”这个数，不只是排序。概率整体偏高或偏低时，AUC 可以完全不变。'),
      labelled('与正则化的关系', '惩罚太弱，概率被推向 0 和 1（过度自信）；惩罚太强，概率被拉向中间（过度保守）。'),
      labelled('读图时', '标出每组的病例数。病例很少的组，点的位置主要是随机波动。')],
     16, spacing=1.3, after=12)
keywords(s, 'calibration curve；reliability diagram；Brier score', 468)

# 17 Q3 --------------------------------------------------------------------------------------------------------
task('探究 Q3 · 实验 E3', 'Q3　只报 AUC 会遗漏什么？',
     '固定的 L2 模型（C = 1）：锁定测试集上的阈值指标和 2,000 次 bootstrap 区间。另用开发集 455 例的五折交叉验证预测，比较近似无惩罚、C = 1、C = 0.01 三个 L2 模型的校准。',
     '写出 TP、FN、TN、FP，用分子分母核算敏感度和特异度并报告 95% 区间；画三个模型的校准图，标出每个点的病例数。',
     '三个模型的 AUC 都很高，校准一样好吗？预测 30% 左右的病例，实际发生率是多少？正则化强度怎样影响概率？',
     notes='参考：近似无惩罚 AUC 0.983、Brier 0.039，概率几乎只有 0 和 1，预测约 1.0 的一组实际 0.95；'
           'C = 1 AUC 0.995、Brier 0.019，各组接近对角线（中间组病例少）；'
           'C = 0.01 AUC 0.991、Brier 0.047，预测 0.28 的一组实际 0.16，预测 0.46 的一组实际 0.76。')

# 18 concept 8: external validation -------------------------------------------------------------------------------
s = new_slide('概念 8 · 外部验证', '外部验证：模型到了新医院还靠得住吗？',
              'Riley 等，BMJ 2024，doi:10.1136/bmj-2023-074820。第 11 讲 E7 已展示过“捷径特征”导致的崩溃，这里不再重复实验。'
              '四中心数据试跑（Cleveland 建模，10 个临床变量，中位数填补，L2）：内部交叉验证 AUC 0.875；Hungary 0.88，VA 0.73，Switzerland 0.72；'
              'Switzerland 平均预测 0.69、实际患病率 0.93。C 从 100 调到 0.01，外部 AUC 变化不到 0.015。')
text(s, L, 112, W, 300,
     [labelled('是什么', '把冻结的完整流程（变量、预处理、模型、阈值）原样用到独立来源的数据上：另一家医院、另一段时间、另一种设备。'),
      labelled('正则化代替不了它', '正则化减少的是对训练样本噪声的依赖，不能消除人群、测量方式和患病率的差异。'
               '第 11 讲 E7：依赖中心代理指标的模型，内部 AUC 0.9997，到模拟的新中心只剩 0.0005。'),
      labelled('看什么', '区分度和校准都要看。新医院患病率不同，概率常整体偏高或偏低，即使 AUC 变化不大。'),
      labelled('只有一个中心的数据时', '做好内部验证（嵌套交叉验证或锁定测试集），并如实写明外部验证还没做。')],
     16, spacing=1.3, after=12)
card(s, L, 392, W, 58,
     [[('想动手试　', {'bold': True, 'color': TEAL}),
       ('第 2 讲的 Heart Disease 四中心数据：在 Cleveland 建模，在 Hungary、VA、Switzerland 上验证。', {})]],
     15, pad=12, anchor=MSO_ANCHOR.MIDDLE)
keywords(s, 'external validation；dataset shift；TRIPOD+AI', 468)

# 19 Q4: design a validation plan -----------------------------------------------------------------------------------
s = new_slide('探究 Q4 · 迁移', 'Q4　为一个小样本高维数据设计验证方案',
              '作业为教学假设，对应课程大纲本讲作业。按划分是否有效、调参是否隔离、报告是否完整、外部验证是否合理来评价。'
              '追问：阳性病例很少时怎样调整折数？只有一个中心时怎样写证据边界？')
text(s, L, 112, W, 52, ['120 位患者、5,000 个组学特征，部分患者重复采样；目标是预测新患者的结局。',
                        '提交一页流程图和说明。'], 18, INK, spacing=1.25)
cards = [('划分', '按什么单位划分？开发集内用什么方法验证？每折有足够的阳性患者吗？'),
         ('建模', '填补、标准化、特征筛选、选 C、定阈值，分别在哪一层、用哪些数据？'),
         ('评价', '报告哪些指标和不确定性？外部验证的数据从哪里来？')]
cw = 276
for i, (head, body) in enumerate(cards):
    x = L + i * (cw + 14)
    rect(s, x, 184, cw, 190, TINT, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, x + 18, 200, cw - 36, 26, head, 20, TEAL, bold=True)
    text(s, x + 18, 238, cw - 36, 130, body, 17, INK, spacing=1.3)
text(s, L, 396, W, 50, '在流程图上标出每一步能用的数据，并用 E1–E3 中至少两项具体数字解释两项设计选择。', 17, WARM, bold=True,
     spacing=1.25)

# 20 summary and flipped class ------------------------------------------------------------------------------------------
s = new_slide('小结与翻转课堂', '带走五句话，准备一次讲解',
              '翻转课堂随机抽签。可追问：哪个环节决定 C？哪批数据只用于评价？另一家医院的校准变差，你先查什么？'
              '评分建议见 teacher-reference.md。')
takeaways = ['正则化改变模型怎样拟合；验证设计决定我们怎样评价它。',
             'L1 稀疏、能选特征但选择不稳定；L2 收缩、稳定。先标准化再惩罚。',
             'C 在开发集内用交叉验证选；嵌套交叉验证评价“选 C + 建模”整个流程。',
             '报告区分度、阈值表现、校准和不确定性，不只报一个 AUC。',
             '正则化不能代替外部验证。']
rect(s, L, 114, 500, 352, TINT, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
y = 130
for i, t_ in enumerate(takeaways, 1):
    rect(s, L + 16, y + 2, 28, 28, TEAL, shape=MSO_SHAPE.OVAL)
    text(s, L + 16, y + 2, 28, 28, str(i), 14, WHITE, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    text(s, L + 56, y + 3, 430, 56, t_, 16, INK, spacing=1.2)
    y += 66
items = [('运行', 'python scripts/run_experiments.py\n结果在仓库根目录 .tmp/lesson12/default/'),
         ('提交', '实验报告（report-template.md，可改写）：E1–E3 的证据和 Q4 的验证方案'),
         ('翻转课堂', '讲清楚：学到了哪些概念、哪个结果改变了你的判断、做实验时遇到了什么问题')]
y = 114
for head, body in items:
    rect(s, 566, y, 342, 110, WARM_TINT if head == '翻转课堂' else 'F1F5F4', shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, 582, y + 12, 310, 22, head, 16, WARM if head == '翻转课堂' else TEAL, bold=True)
    text(s, 582, y + 40, 310, 64, body.split('\n'), 14, INK, spacing=1.2, after=2)
    y += 121

prs.core_properties.title = '第 12 讲　过拟合的对抗：正则化与验证策略'
prs.save(OUT)
print(f'saved {OUT} ({len(prs.slides)} slides)')
