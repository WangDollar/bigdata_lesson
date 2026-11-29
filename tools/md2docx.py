"""把作业报告 / 讲稿（Markdown）转成排好版的 Word。各讲通用。

用法：
    python tools/md2docx.py lessons/11-xxx/report/作业.md            # 生成同名 .docx
    python tools/md2docx.py a.md b.md --toc                          # 多个文件；加目录
    python tools/md2docx.py 作业.md -o 提交/作业.docx --chapter-break  # 指定输出；一级标题另起一页

标题从哪来（二选一）：
  1. YAML 头：title / subtitle / author（第 9、10 讲最终版的写法）
  2. 第一行 `# 标题 —— 副标题`：这一行当封面标题，其余标题自动升一级

做的事：
  - 生成中文 Word 模板：正文宋体 + Times New Roman，标题黑体，A4，标题一律黑色
  - Unicode 上下标（σ²、x₁）换成 Word 真上下标
  - 表格：三线表，按内容分配列宽，数字列居中，小表不跨页，长表重复表头
  - 引用块（> ...）变成左侧蓝条的提示框
  - 图片居中并自动编号“图 N”；页眉（标题 / 副标题）+ 页脚“第 X 页 / 共 Y 页”
  - --toc 时加目录：Word 打开时会问“是否更新域”，点“是”就生成页码；
    加 --word 则直接调用本机 Microsoft Word 生成好（Word 可能弹权限框，需要点允许）

依赖：pandoc ≥ 3（brew install pandoc），Python 标准库即可。
"""
import argparse
import io
import math
import platform
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

# ---------- 1. 预处理 Markdown ----------
SUP = {'⁰': '0', '¹': '1', '²': '2', '³': '3', '⁴': '4', '⁵': '5', '⁶': '6', '⁷': '7', '⁸': '8', '⁹': '9',
       '⁻': '−', '⁺': '+', 'ᵀ': 'T', 'ⁿ': 'n'}
SUBS = {'₀': '0', '₁': '1', '₂': '2', '₃': '3', '₄': '4', '₅': '5', '₆': '6', '₇': '7', '₈': '8', '₉': '9',
        '₊': '+', '₋': '−', 'ᵢ': 'i', 'ⱼ': 'j', 'ₖ': 'k', 'ₙ': 'n'}
SUP_RE = re.compile('[' + ''.join(SUP) + ']+')
SUB_RE = re.compile('[' + ''.join(SUBS) + ']+')


def split_yaml(text):
    """返回 (yaml 原文或 '', 正文)。"""
    if text.startswith('---\n'):
        end = text.find('\n---\n', 4)
        if end > 0:
            return text[:end + 5], text[end + 5:]
    return '', text


def convert_scripts(body):
    """正文里的 Unicode 上下标 → pandoc 的 ^上标^ / ~下标~；代码块和 $$ 公式不动。"""
    out, in_code = [], False
    for line in body.split('\n'):
        if line.lstrip().startswith('```'):
            in_code = not in_code
            out.append(line)
            continue
        if in_code or line.startswith('$$'):
            out.append(line)
            continue
        line = SUP_RE.sub(lambda m: '^' + ''.join(SUP[c] for c in m.group()) + '^', line)
        line = SUB_RE.sub(lambda m: '~' + ''.join(SUBS[c] for c in m.group()) + '~', line)
        out.append(line)
    return '\n'.join(out)


def heading_levels(body):
    levels, in_code = [], False
    for line in body.split('\n'):
        if line.lstrip().startswith('```'):
            in_code = not in_code
        elif not in_code:
            m = re.match(r'(#{1,6}) ', line)
            if m:
                levels.append(len(m.group(1)))
    return levels


def yaml_value(yaml, key):
    m = re.search(rf'(?m)^{key}:\s*"?(.*?)"?\s*$', yaml)
    return m.group(1) if m else ''


def prepare(text):
    """返回 (给 pandoc 的 md, title, subtitle, 是否升级标题)。"""
    yaml, body = split_yaml(text)
    title, subtitle, shift = yaml_value(yaml, 'title'), yaml_value(yaml, 'subtitle'), False
    if not title:
        first, _, rest = body.lstrip('\n').partition('\n')
        if first.startswith('# '):
            parts = [t.strip() for t in re.split(r'\s+——\s*|\s*——\s+', first[2:], maxsplit=1)]
            title, subtitle = parts[0], (parts[1] if len(parts) > 1 else '')
            body = rest
            shift = bool(heading_levels(body)) and min(heading_levels(body)) >= 2
            meta = f'title: "{title}"\n' + (f'subtitle: "{subtitle}"\n' if subtitle else '')
            yaml = '---\n' + meta + (yaml[4:] if yaml else '---\n')
    body = re.sub(r'(?m)^(---|\*\*\*|___)\s*$', '', body)      # Word 里不需要水平分隔线，靠标题分层
    body = convert_scripts(body)
    assert '~~' not in body, '两个相邻的下标会被 pandoc 当成删除线，请在中间加空格'
    return yaml + body, title, subtitle, shift


# ---------- 2. Word 模板 ----------
BODY_FONT, BODY_EA, HEAD_FONT, HEAD_EA = "Times New Roman", "SimSun", "Arial", "SimHei"
PAGE_W, MARGIN_LR = 11906, 1247
TEXT_W = PAGE_W - 2 * MARGIN_LR                     # 版心宽度（twips）
ACCENT = "2A78D6"


def rfonts(a, ea):
    return f'<w:rFonts w:ascii="{a}" w:hAnsi="{a}" w:eastAsia="{ea}" w:cs="{a}" />'


HEAD_RFONTS = rfonts(HEAD_FONT, HEAD_EA)


def edit_style(xml, sid, fn):
    pat = re.compile(r'<w:style [^>]*w:styleId="%s".*?</w:style>' % sid, re.S)
    assert pat.search(xml), sid
    return pat.sub(lambda m: fn(m.group(0)), xml, count=1)


def upsert_style(xml, sid, block):
    pat = re.compile(r'<w:style [^>]*w:styleId="%s".*?</w:style>' % sid, re.S)
    if pat.search(xml):
        return pat.sub(lambda m: block, xml, count=1)
    return xml.replace("</w:styles>", block + "\n</w:styles>")


def heading(sz):
    def fn(block):
        block = re.sub(r"<w:rFonts[^>]*/>", HEAD_RFONTS, block)
        block = re.sub(r"<w:color [^>]*/>", '<w:color w:val="000000" />', block)
        if sz:
            block = re.sub(r'<w:sz w:val="\d+" ?/>', f'<w:sz w:val="{sz}" />', block)
            block = re.sub(r'<w:szCs w:val="\d+" ?/>', f'<w:szCs w:val="{sz}" />', block)
        return block
    return fn


def pstyle(sid, name, ppr, rpr="", based="Normal", extra=""):
    return (f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{name}" /><w:basedOn w:val="{based}" />{extra}'
            f"<w:qFormat /><w:pPr>{ppr}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>")


def sz(half_points):
    return f'<w:sz w:val="{half_points}" /><w:szCs w:val="{half_points}" />'


def styles(chapter_break):
    brk = "<w:pageBreakBefore />" if chapter_break else ""
    h1_before = "0" if chapter_break else "480"
    return {
        "BodyText": pstyle("BodyText", "Body Text", '<w:spacing w:before="60" w:after="60" /><w:jc w:val="both" />', extra='<w:link w:val="BodyTextChar" />'),
        "FirstParagraph": pstyle("FirstParagraph", "First Paragraph", '<w:spacing w:before="60" w:after="60" /><w:jc w:val="both" />', based="BodyText"),
        "Title": pstyle("Title", "Title", '<w:spacing w:before="2400" w:after="240" w:line="240" w:lineRule="auto" /><w:jc w:val="center" />',
                        HEAD_RFONTS + '<w:b /><w:bCs /><w:color w:val="000000" />' + sz(44)),
        "Subtitle": pstyle("Subtitle", "Subtitle", '<w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto" /><w:jc w:val="center" />',
                           HEAD_RFONTS + '<w:color w:val="404040" />' + sz(30)),
        "Author": pstyle("Author", "Author", '<w:spacing w:before="900" w:after="0" /><w:jc w:val="center" />', sz(24)),
        "Date": pstyle("Date", "Date", '<w:spacing w:before="120" w:after="0" /><w:jc w:val="center" />', sz(24)),
        "Heading1": pstyle("Heading1", "heading 1",
                           f'<w:keepNext /><w:keepLines />{brk}'
                           '<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="4" w:color="808080" /></w:pBdr>'
                           f'<w:spacing w:before="{h1_before}" w:after="240" w:line="240" w:lineRule="auto" /><w:outlineLvl w:val="0" />',
                           HEAD_RFONTS + '<w:b /><w:bCs /><w:color w:val="000000" />' + sz(32), extra='<w:next w:val="BodyText" />'),
        "Heading2": pstyle("Heading2", "heading 2",
                           '<w:keepNext /><w:keepLines /><w:spacing w:before="320" w:after="120" w:line="240" w:lineRule="auto" /><w:outlineLvl w:val="1" />',
                           HEAD_RFONTS + '<w:b /><w:bCs /><w:color w:val="000000" />' + sz(26), extra='<w:next w:val="BodyText" />'),
        "TOCHeading": pstyle("TOCHeading", "TOC Heading",
                             '<w:keepNext /><w:pageBreakBefore /><w:spacing w:before="0" w:after="240" /><w:jc w:val="center" /><w:outlineLvl w:val="9" />',
                             HEAD_RFONTS + '<w:b /><w:bCs /><w:color w:val="000000" />' + sz(32)),
        "TOC1": pstyle("TOC1", "toc 1", f'<w:tabs><w:tab w:val="right" w:leader="dot" w:pos="{TEXT_W - 10}" /></w:tabs><w:spacing w:before="90" w:after="0" w:line="264" w:lineRule="auto" />',
                       HEAD_RFONTS + "<w:b /><w:bCs />", extra='<w:next w:val="Normal" /><w:uiPriority w:val="39" /><w:unhideWhenUsed />'),
        "TOC2": pstyle("TOC2", "toc 2", f'<w:tabs><w:tab w:val="right" w:leader="dot" w:pos="{TEXT_W - 10}" /></w:tabs><w:spacing w:before="0" w:after="0" w:line="264" w:lineRule="auto" /><w:ind w:left="420" />',
                       "", extra='<w:next w:val="Normal" /><w:uiPriority w:val="39" /><w:unhideWhenUsed />'),
        "Caption": pstyle("Caption", "caption", '<w:keepLines /><w:spacing w:before="60" w:after="240" w:line="240" w:lineRule="auto" /><w:jc w:val="center" />',
                          '<w:color w:val="404040" />' + sz(19)),
        "CaptionedFigure": pstyle("CaptionedFigure", "Captioned Figure", '<w:keepNext /><w:spacing w:before="160" w:after="0" w:line="240" w:lineRule="auto" /><w:jc w:val="center" />',
                                  based="Figure"),
        "Header": pstyle("Header", "header",
                         f'<w:pBdr><w:bottom w:val="single" w:sz="4" w:space="4" w:color="A6A6A6" /></w:pBdr><w:tabs><w:tab w:val="right" w:pos="{TEXT_W}" /></w:tabs>'
                         '<w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto" />',
                         '<w:color w:val="7F7F7F" />' + sz(17), extra='<w:uiPriority w:val="99" /><w:unhideWhenUsed />'),
        "Footer": pstyle("Footer", "footer", '<w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto" /><w:jc w:val="center" />',
                         '<w:color w:val="595959" />' + sz(18), extra='<w:uiPriority w:val="99" /><w:unhideWhenUsed />'),
        "SourceCode": f"""<w:style w:type="paragraph" w:customStyle="1" w:styleId="SourceCode">
    <w:name w:val="Source Code" /><w:basedOn w:val="Normal" /><w:link w:val="VerbatimChar" />
    <w:pPr>
      <w:pBdr>
        <w:top w:val="single" w:sz="4" w:space="4" w:color="D9D9D9" /><w:left w:val="single" w:sz="4" w:space="4" w:color="D9D9D9" />
        <w:bottom w:val="single" w:sz="4" w:space="4" w:color="D9D9D9" /><w:right w:val="single" w:sz="4" w:space="4" w:color="D9D9D9" />
      </w:pBdr>
      <w:shd w:val="clear" w:color="auto" w:fill="F7F7F5" />
      <w:autoSpaceDE w:val="0" /><w:autoSpaceDN w:val="0" />
      <w:spacing w:before="120" w:after="160" w:line="240" w:lineRule="auto" />
      <w:ind w:left="100" w:right="100" /><w:jc w:val="left" />
    </w:pPr>
    <w:rPr>{rfonts("Consolas", BODY_EA)}{sz(16)}</w:rPr>
  </w:style>""",
        "CalloutTable": f"""<w:style w:type="table" w:customStyle="1" w:styleId="CalloutTable">
    <w:name w:val="Callout Table" /><w:basedOn w:val="TableNormal" />
    <w:rPr>{sz(21)}</w:rPr>
    <w:tblPr>
      <w:tblBorders>
        <w:top w:val="nil" /><w:left w:val="single" w:sz="24" w:space="0" w:color="{ACCENT}" />
        <w:bottom w:val="nil" /><w:right w:val="nil" /><w:insideH w:val="nil" /><w:insideV w:val="nil" />
      </w:tblBorders>
      <w:tblCellMar>
        <w:top w:w="110" w:type="dxa" /><w:left w:w="220" w:type="dxa" /><w:bottom w:w="110" w:type="dxa" /><w:right w:w="220" w:type="dxa" />
      </w:tblCellMar>
    </w:tblPr>
    <w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="F2F6FB" /></w:tcPr>
  </w:style>""",
    }


TABLE_STYLE = """<w:style w:type="table" w:default="1" w:styleId="Table">
    <w:name w:val="Table" /><w:basedOn w:val="TableNormal" /><w:qFormat />
    <w:rPr><w:sz w:val="19" /><w:szCs w:val="19" /></w:rPr>
    <w:tblPr>
      <w:tblInd w:w="0" w:type="dxa" />
      <w:tblBorders>
        <w:top w:val="single" w:sz="12" w:space="0" w:color="262626" /><w:left w:val="nil" />
        <w:bottom w:val="single" w:sz="12" w:space="0" w:color="262626" /><w:right w:val="nil" />
        <w:insideH w:val="single" w:sz="4" w:space="0" w:color="D9D9D9" /><w:insideV w:val="nil" />
      </w:tblBorders>
      <w:tblCellMar>
        <w:top w:w="30" w:type="dxa" /><w:left w:w="90" w:type="dxa" /><w:bottom w:w="30" w:type="dxa" /><w:right w:w="90" w:type="dxa" />
      </w:tblCellMar>
    </w:tblPr>
    <w:tblStylePr w:type="firstRow">
      <w:rPr><w:b /><w:bCs /></w:rPr>
      <w:tcPr>
        <w:tcBorders><w:bottom w:val="single" w:sz="6" w:space="0" w:color="262626" /></w:tcBorders>
        <w:shd w:val="clear" w:color="auto" w:fill="F2F2F2" /><w:vAlign w:val="bottom" />
      </w:tcPr>
    </w:tblStylePr>
  </w:style>"""


def write_zip(path, files):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zout:
        for n, b in files.items():
            zout.writestr(n, b)


def build_reference(path, chapter_break):
    src = path.with_name("pandoc-default.docx")
    subprocess.run(["pandoc", "-o", str(src), "--print-default-data-file", "reference.docx"], check=True)
    with zipfile.ZipFile(src) as zin:
        files = {n: zin.read(n) for n in zin.namelist()}
    s = files["word/styles.xml"].decode("utf-8")
    s = re.sub(r"(<w:rPrDefault>\s*<w:rPr>\s*)<w:rFonts[^>]*/>", r"\1" + rfonts(BODY_FONT, BODY_EA), s)
    s = re.sub(r'(<w:rPrDefault>.*?)<w:sz w:val="24" />\s*<w:szCs w:val="24" />',
               r'\1<w:sz w:val="22" /><w:szCs w:val="22" />', s, flags=re.S)
    s = re.sub(r'<w:pPrDefault>\s*<w:pPr>\s*<w:spacing w:after="200" />',
               '<w:pPrDefault><w:pPr><w:spacing w:after="80" w:line="312" w:lineRule="auto" />', s)
    for sid, size in (("Heading3", 23), ("Heading4", 22)):
        s = edit_style(s, sid, heading(size))
    for sid, block in styles(chapter_break).items():
        s = upsert_style(s, sid, block)
    s = edit_style(s, "Table", lambda b: TABLE_STYLE)
    s = edit_style(s, "VerbatimChar", lambda b: re.sub(r'<w:sz(?:Cs)? w:val="\d+" ?/>', "", re.sub(r"<w:rFonts[^>]*/>", rfonts("Consolas", BODY_EA), b)))
    files["word/styles.xml"] = s.encode("utf-8")
    d = files["word/document.xml"].decode("utf-8")
    d = re.sub(r"<w:sectPr>.*?</w:sectPr>",
               '<w:sectPr><w:footnotePr><w:numRestart w:val="eachSect" /></w:footnotePr>'
               f'<w:pgSz w:w="{PAGE_W}" w:h="16838" />'
               f'<w:pgMar w:top="1418" w:right="{MARGIN_LR}" w:bottom="1418" w:left="{MARGIN_LR}" w:header="851" w:footer="851" w:gutter="0" />'
               "</w:sectPr>", d, flags=re.S)
    files["word/document.xml"] = d.encode("utf-8")
    write_zip(path, files)


# 引用块 → 单格表格，Word 里能把整段内容（含列表）框进同一个底色框
CALLOUT_LUA = """
function BlockQuote(el)
  local body = {attr = pandoc.Attr(), body = {pandoc.Row({pandoc.Cell(el.content)})}, head = {}, row_head_columns = 0}
  return pandoc.Table({long = {}, short = {}}, {{pandoc.AlignDefault, 1.0}}, pandoc.TableHead(), {body}, pandoc.TableFoot(),
                      pandoc.Attr("", {"callout"}))
end
"""


# ---------- 3. 排版后处理（document.xml） ----------
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

# OOXML 对子元素顺序有要求，顺序错了 Word 会报文件损坏
PPR_ORDER = ("pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs "
             "suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd "
             "snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment "
             "textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange").split()
TBLPR_ORDER = ("tblStyle tblpPr tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW jc tblCellSpacing tblInd "
               "tblBorders shd tblLayout tblCellMar tblLook tblCaption tblDescription").split()
TCPR_ORDER = "cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection tcFitText vAlign hideMark".split()
SECT_ORDER = ("headerReference footerReference footnotePr endnotePr type pgSz pgMar paperSrc pgBorders lnNumType pgNumType "
              "cols formProt vAlign noEndnote titlePg textDirection bidi rtlGutter docGrid printerSettings").split()


def w(tag):
    return f"{{{W_NS}}}{tag}"


def local(el):
    return el.tag.rsplit("}", 1)[-1]


def put(parent, tag, order, attrs=None):
    """按规定顺序在 parent 下放一个子元素（同名旧元素先删掉）。"""
    for old in parent.findall(w(tag)):
        parent.remove(old)
    el = ET.Element(w(tag), {w(k): str(v) for k, v in (attrs or {}).items()})
    rank = order.index(tag)
    pos = next((i for i, c in enumerate(parent) if local(c) in order and order.index(local(c)) > rank), len(parent))
    parent.insert(pos, el)
    return el


def first_child(parent, tag):
    el = parent.find(w(tag))
    if el is None:
        el = ET.Element(w(tag))
        parent.insert(0, el)
    return el


def ppr(p):
    return first_child(p, "pPr")


def style_of(p):
    s = p.find(f"{w('pPr')}/{w('pStyle')}")
    return s.get(w("val")) if s is not None else ""


def set_spacing(p, **kw):
    sp = ppr(p).find(w("spacing"))
    if sp is None:
        sp = put(ppr(p), "spacing", PPR_ORDER)
    for k, v in kw.items():
        sp.set(w(k), str(v))
    if "line" in kw:
        sp.set(w("lineRule"), "auto")


def text_of(el):
    return "".join(t.text or "" for t in el.iter(w("t")))


def em_width(s):
    """按 Times New Roman / 宋体估算显示宽度（单位：字号 em）。"""
    total = 0.0
    for ch in s:
        o = ord(ch)
        if ch == " ":
            total += 0.25
        elif "A" <= ch <= "Z":
            total += 0.66
        elif o < 128:
            total += 0.5
        elif 0x2E80 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF or 0xFF00 <= o <= 0xFFEF or 0x3000 <= o <= 0x303F:
            total += 1.0
        else:
            total += 0.6
    return total


def longest_token(s):
    return max((em_width(t) for t in re.findall(r"[\x21-\x7e]+", s)), default=0.0)


NUMERIC = re.compile(r"^\s*(?:[+\-−–±]?\s?\d|—|–|-?$)")
TABLE_EM, CELL_PAD = 190, 220                      # 表格字号 9.5 磅 = 190 twips；左右单元格边距 + 余量


def allocate(need, minw, weight, total):
    """短列给足不换行的宽度，剩下的按平均内容长度分给长列，再保证每列不低于最长英文词宽。"""
    n = len(need)
    if sum(need) <= total:
        return [x + (total - sum(need)) * x / sum(need) for x in need]
    fixed = {}
    while True:
        free = [c for c in range(n) if c not in fixed]
        if not free:
            break
        share = (total - sum(fixed.values())) / len(free)
        newly = [c for c in free if need[c] <= share]
        if not newly:
            break
        fixed.update({c: need[c] for c in newly})
    free = [c for c in range(n) if c not in fixed]
    rem = total - sum(fixed.values())
    wsum = sum(weight[c] for c in free) or 1
    width = dict(fixed)
    width.update({c: rem * weight[c] / wsum for c in free})
    short = [c for c in free if width[c] < minw[c]]
    if short:
        give = sum(minw[c] - width[c] for c in short)
        donors = [c for c in free if c not in short]
        slack = sum(width[c] - minw[c] for c in donors)
        for c in short:
            width[c] = minw[c]
        for c in donors:
            width[c] -= give * (width[c] - minw[c]) / slack if slack > 0 else 0
    return [width[c] for c in range(n)]


def format_callout(tbl):
    tblPr = tbl.find(w("tblPr"))
    for c in list(tblPr):
        tblPr.remove(c)
    put(tblPr, "tblStyle", TBLPR_ORDER, {"val": "CalloutTable"})
    put(tblPr, "tblW", TBLPR_ORDER, {"w": TEXT_W, "type": "dxa"})
    put(tblPr, "tblInd", TBLPR_ORDER, {"w": 0, "type": "dxa"})
    borders = put(tblPr, "tblBorders", TBLPR_ORDER)
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        attrs = {"val": "single", "sz": 24, "space": 0, "color": ACCENT} if side == "left" else {"val": "nil"}
        ET.SubElement(borders, w(side), {w(k): str(v) for k, v in attrs.items()})
    put(tblPr, "tblLayout", TBLPR_ORDER, {"type": "fixed"})
    mar = put(tblPr, "tblCellMar", TBLPR_ORDER)
    for side, v in (("top", 110), ("left", 220), ("bottom", 110), ("right", 220)):
        ET.SubElement(mar, w(side), {w("w"): str(v), w("type"): "dxa"})
    put(tblPr, "tblLook", TBLPR_ORDER, {"val": "0000", "firstRow": 0, "lastRow": 0, "firstColumn": 0, "lastColumn": 0, "noHBand": 1, "noVBand": 1})
    for g in tbl.find(w("tblGrid")):
        g.set(w("w"), str(TEXT_W))
    for tr in tbl.findall(w("tr")):
        put(first_child(tr, "trPr"), "cantSplit", ["cantSplit"])
        for tc in tr.findall(w("tc")):
            tcPr = first_child(tc, "tcPr")
            put(tcPr, "tcW", TCPR_ORDER, {"w": TEXT_W, "type": "dxa"})
            put(tcPr, "shd", TCPR_ORDER, {"val": "clear", "color": "auto", "fill": "F2F6FB"})
            ps = tc.findall(w("p"))
            if ps:
                set_spacing(ps[0], before=0)
                set_spacing(ps[-1], after=0)


def format_table(tbl):
    rows = tbl.findall(w("tr"))
    grid = tbl.find(w("tblGrid")).findall(w("gridCol"))
    ncols = len(grid)
    cells = [tr.findall(w("tc")) for tr in rows]
    if not all(len(r) == ncols for r in cells):            # 有合并单元格：保持 pandoc 原样
        return False
    paras = [[[text_of(p) for p in tc.iter(w("p"))] or [""] for tc in r] for r in cells]
    body = paras[1:] or paras

    need = [max(em_width(t) for r in paras for t in r[c]) * TABLE_EM + CELL_PAD for c in range(ncols)]
    minw = [max(longest_token(t) for r in paras for t in r[c]) * TABLE_EM + CELL_PAD for c in range(ncols)]
    minw = [max(m, min(em_width("".join(paras[0][c])), 8) * TABLE_EM + CELL_PAD) for c, m in enumerate(minw)]
    weight = [sum(em_width("".join(r[c])) for r in body) / max(len(body), 1) + 1 for c in range(ncols)]
    widths = [int(x) for x in allocate(need, minw, weight, TEXT_W)]
    widths[widths.index(max(widths))] += TEXT_W - sum(widths)
    for g, x in zip(grid, widths):
        g.set(w("w"), str(x))
    tblPr = tbl.find(w("tblPr"))
    put(tblPr, "tblW", TBLPR_ORDER, {"w": TEXT_W, "type": "dxa"})
    put(tblPr, "tblLayout", TBLPR_ORDER, {"type": "fixed"})

    # 数字列居中（第一列是行名，始终左对齐）
    numeric = [c > 0 and sum(bool(NUMERIC.match("".join(r[c]))) for r in body) >= 0.7 * len(body)
               and max(em_width("".join(r[c])) for r in body) <= 14 for c in range(ncols)]

    # 估算表高：小表整表不跨页，大表只保证表头不孤悬页底；长表跨页时重复表头
    lines = [max(max(1, math.ceil(em_width(t) * TABLE_EM / max(widths[c] - CELL_PAD, 1))) for c in range(ncols) for t in r[c]) for r in paras]
    height_pt = sum(n * 13 + 4 for n in lines)
    keep_rows = len(rows) - 1 if height_pt < 330 else min(2, len(rows) - 1)

    for i, (tr, r) in enumerate(zip(rows, cells)):
        put(first_child(tr, "trPr"), "cantSplit", ["cantSplit"])
        for c, tc in enumerate(r):
            put(first_child(tc, "tcPr"), "tcW", TCPR_ORDER, {"w": widths[c], "type": "dxa"})
            for p in tc.iter(w("p")):
                set_spacing(p, before=24, after=24, line=264)
                put(ppr(p), "jc", PPR_ORDER, {"val": "center" if numeric[c] else "left"})
                if i < keep_rows:
                    put(ppr(p), "keepNext", PPR_ORDER)
    return True


def number_captions(body):
    n = 0
    for p in body.iter(w("p")):
        if style_of(p) == "ImageCaption":
            n += 1
            r = ET.Element(w("r"))
            rpr = ET.SubElement(r, w("rPr"))
            ET.SubElement(rpr, w("b"))
            ET.SubElement(rpr, w("bCs"))
            t = ET.SubElement(r, w("t"), {XML_SPACE: "preserve"})
            t.text = f"图 {n}　"
            p.insert(1, r)
    return n


def left_align_long_code(body):
    """正文里有很长的行内代码（路径）时改为左对齐，否则两端对齐会把这一行的字距拉得很开。"""
    for p in body.findall(w("p")):
        for r in p.findall(w("r")):
            rs = r.find(f"{w('rPr')}/{w('rStyle')}")
            if rs is not None and rs.get(w("val")) == "VerbatimChar" and len(text_of(r)) >= 18:
                put(ppr(p), "jc", PPR_ORDER, {"val": "left"})
                break


def space_around_tables(body):
    kids = list(body)
    for i, el in enumerate(kids):
        if local(el) != "tbl":
            continue
        prev = kids[i - 1] if i > 0 else None
        nxt = kids[i + 1] if i + 1 < len(kids) else None
        if prev is not None and local(prev) == "p" and not style_of(prev).startswith("Heading"):
            set_spacing(prev, after=120)
            if text_of(prev).rstrip().endswith(("：", ":")):
                put(ppr(prev), "keepNext", PPR_ORDER)
        if nxt is not None and local(nxt) == "p" and not style_of(nxt).startswith("Heading"):
            set_spacing(nxt, before=180)


def arrange_cover(body):
    """第一个一级标题之前的内容（标题、姓名栏、说明框）算封面；目录挪到封面之后，正文另起一页。"""
    kids = list(body)
    first_h1 = next((el for el in kids if local(el) == "p" and style_of(el) == "Heading1"), None)
    if first_h1 is None:
        return
    sdt = body.find(w("sdt"))
    if sdt is not None:
        body.remove(sdt)
        body.insert(list(body).index(first_h1), sdt)          # 目录标题样式自带分页
    put(ppr(first_h1), "pageBreakBefore", PPR_ORDER)
    for el in list(body)[: list(body).index(sdt if sdt is not None else first_h1)]:
        if local(el) == "p" and text_of(el).startswith(("姓名", "学号", "小组")):
            put(ppr(el), "jc", PPR_ORDER, {"val": "center"})
            set_spacing(el, before=900, after=900)


def xml_escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def run_xml(text):
    return f'<w:r><w:t xml:space="preserve">{xml_escape(text)}</w:t></w:r>'


def field_xml(code):
    return (f'<w:r><w:fldChar w:fldCharType="begin" /></w:r><w:r><w:instrText xml:space="preserve"> {code} </w:instrText></w:r>'
            '<w:r><w:fldChar w:fldCharType="separate" /></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end" /></w:r>')


def add_header_footer(files, sect, title, subtitle):
    """页眉：左标题右副标题；页脚：第 X 页 / 共 Y 页。封面不显示（titlePg）。"""
    head = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:{{tag}} xmlns:w="{W_NS}" xmlns:r="{R_NS}">'
    files["word/header1.xml"] = (head.format(tag="hdr") + '<w:p><w:pPr><w:pStyle w:val="Header" /></w:pPr>'
                                 + run_xml(title) + "<w:r><w:tab /></w:r>" + run_xml(subtitle) + "</w:p></w:hdr>").encode("utf-8")
    files["word/footer1.xml"] = (head.format(tag="ftr") + '<w:p><w:pPr><w:pStyle w:val="Footer" /></w:pPr>'
                                 + run_xml("第 ") + field_xml("PAGE") + run_xml(" 页 / 共 ") + field_xml("NUMPAGES") + run_xml(" 页")
                                 + "</w:p></w:ftr>").encode("utf-8")
    rels = files["word/_rels/document.xml.rels"].decode("utf-8")
    rels = rels.replace("</Relationships>",
                        f'<Relationship Id="rIdHdr1" Type="{R_NS}/header" Target="header1.xml" />'
                        f'<Relationship Id="rIdFtr1" Type="{R_NS}/footer" Target="footer1.xml" /></Relationships>')
    files["word/_rels/document.xml.rels"] = rels.encode("utf-8")
    ct = files["[Content_Types].xml"].decode("utf-8")
    ct = ct.replace("</Types>",
                    '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml" />'
                    '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml" /></Types>')
    files["[Content_Types].xml"] = ct.encode("utf-8")
    for tag, rid in (("footerReference", "rIdFtr1"), ("headerReference", "rIdHdr1")):
        sect.insert(0, ET.Element(w(tag), {w("type"): "default", f"{{{R_NS}}}id": rid}))
    put(sect, "titlePg", SECT_ORDER)


def postprocess(path, title, subtitle, toc):
    with zipfile.ZipFile(path) as zin:
        files = {n: zin.read(n) for n in zin.namelist()}
    xml = files["word/document.xml"].decode("utf-8")
    for prefix, uri in re.findall(r'xmlns:(\w+)="([^"]+)"', xml[:3000]):
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(xml)
    body = root.find(w("body"))

    n_callout = n_table = 0
    for tbl in list(body.iter(w("tbl"))):
        first_row = tbl.find(w("tr"))
        is_header = first_row is not None and first_row.find(f"{w('trPr')}/{w('tblHeader')}") is not None
        if len(tbl.find(w("tblGrid"))) == 1 and not is_header:
            format_callout(tbl)
            n_callout += 1
        elif format_table(tbl):
            n_table += 1
    space_around_tables(body)
    left_align_long_code(body)
    if title:
        arrange_cover(body)
    n_fig = number_captions(body)
    if title:
        add_header_footer(files, body.find(w("sectPr")), title, subtitle)

    st = files["word/settings.xml"].decode("utf-8")
    if "<w:compat>" not in st:
        st = st.replace("<w:rsids", '<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15" /></w:compat><w:rsids', 1)
        files["word/settings.xml"] = st.encode("utf-8")

    buf = io.BytesIO()
    ET.ElementTree(root).write(buf, xml_declaration=True, encoding="UTF-8")
    files["word/document.xml"] = buf.getvalue()
    write_zip(path, files)
    return n_table, n_callout, n_fig


# ---------- 4. 目录 ----------
WORD_APP = Path("/Applications/Microsoft Word.app")


def refresh_toc_with_word(path):
    """用 Word 生成目录（含页码）后另存。在临时目录里做，避免沙盒权限弹窗。成功返回 True。"""
    if platform.system() != "Darwin" or not WORD_APP.exists():
        return False
    work = Path(tempfile.mkdtemp())
    tmp = work / "report.docx"
    shutil.copy(path, tmp)
    script = f'''
    tell application "Microsoft Word"
        open (POSIX file "{tmp}")
        set d to active document
        update (table of contents 1 of d)
        save d
        close d saving no
    end tell
    '''
    try:
        subprocess.run(["osascript", "-e", script], check=True, capture_output=True, text=True, timeout=180)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        print("  Word 刷新目录失败，改为打开时提示更新：", getattr(e, "stderr", e))
        return False
    shutil.copy(tmp, path)
    shutil.rmtree(work)
    return True


def request_field_update(path):
    """让 Word 打开时询问是否更新域，目录才会自动生成。按 OOXML 顺序插在 compat / rsids 之前。"""
    with zipfile.ZipFile(path) as zin:
        files = {n: zin.read(n) for n in zin.namelist()}
    st = files["word/settings.xml"].decode("utf-8")
    if "updateFields" not in st:
        anchor = "<w:compat>" if "<w:compat>" in st else "<w:rsids"
        st = st.replace(anchor, '<w:updateFields w:val="true" />' + anchor, 1)
        files["word/settings.xml"] = st.encode("utf-8")
        write_zip(path, files)


# ---------- 5. 组装 ----------
def build(md_path, out, toc, chapter_break, word_toc):
    md, title, subtitle, shift = prepare(md_path.read_text(encoding="utf-8"))
    work = Path(tempfile.mkdtemp())
    try:
        (work / "report.md").write_text(md, encoding="utf-8")
        (work / "callout.lua").write_text(CALLOUT_LUA, encoding="utf-8")
        build_reference(work / "reference.docx", chapter_break)
        cmd = ["pandoc", str(work / "report.md"), "-f", "markdown+lists_without_preceding_blankline", "-o", str(out),
               "--reference-doc", str(work / "reference.docx"), "--resource-path", str(md_path.parent),
               "--lua-filter", str(work / "callout.lua"), "--syntax-highlighting=none", "-M", "lang=zh-CN"]
        if shift:
            cmd.append("--shift-heading-level-by=-1")
        if toc:
            cmd += ["--toc", "--toc-depth=2", "-M", "toc-title=目录"]
        proc = subprocess.run(cmd, stderr=subprocess.PIPE, text=True)
        if proc.returncode:
            raise SystemExit(proc.stderr)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    n_table, n_callout, n_fig = postprocess(out, title, subtitle, toc)
    note = ""
    if toc:
        if word_toc and refresh_toc_with_word(out):
            note = "，目录已用 Word 生成"
        else:
            request_field_update(out)
            note = "，目录在打开时更新"
    print(f"{out}  （{n_table} 张表、{n_callout} 个提示框、{n_fig} 张图{note}）")


def main():
    ap = argparse.ArgumentParser(description="Markdown 作业报告 → 排好版的 Word")
    ap.add_argument("md", nargs="+", type=Path, help="一个或多个 .md 文件")
    ap.add_argument("-o", "--output", type=Path, help="输出路径（只给一个 md 时可用；默认同名 .docx）")
    ap.add_argument("--toc", action="store_true", help="封面后加目录")
    ap.add_argument("--chapter-break", action="store_true", help="每个一级标题另起一页")
    ap.add_argument("--word", action="store_true", help="配合 --toc：用本机 Microsoft Word 把目录页码直接生成好（可能弹权限框）")
    a = ap.parse_args()
    if a.output and len(a.md) > 1:
        ap.error("-o 只能配合单个 md 文件")
    if not shutil.which("pandoc"):
        raise SystemExit("找不到 pandoc：brew install pandoc")
    for md in a.md:
        md = md.resolve()
        out = (a.output or md.with_suffix(".docx")).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        build(md, out, a.toc, a.chapter_break, a.word)


if __name__ == "__main__":
    main()
