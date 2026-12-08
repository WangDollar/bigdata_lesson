"""把作业报告 / 讲稿（Markdown）转成排好版的 Word。各讲通用。

用法：
    python tools/md2docx.py lessons/11-xxx/report/作业.md            # 生成同名 .docx
    python tools/md2docx.py a.md b.md --toc                          # 多个文件；加目录
    python tools/md2docx.py 作业.md -o 提交/作业.docx --chapter-break  # 指定输出；一级标题另起一页

标题从哪来（二选一）：
  1. YAML 头：title / subtitle / author（第 9、10 讲最终版的写法）
  2. 第一行 `# 标题 —— 副标题`（或下一段单独写 `**——副标题**`）：这一行当封面标题，其余标题自动升一级

做的事：
  - 生成中文 Word 模板：正文宋体 + Times New Roman，标题黑体，A4，标题一律黑色
  - Unicode 上下标（σ²、x₁）换成 Word 真上下标；中文行里的直引号 "…" 换成 “…”
  - 表格：三线表，按内容分配列宽，数字列居中，小表不跨页，长表重复表头
  - 引用块（> ...）变成左侧蓝条的提示框
  - 封面只放标题、副标题、姓名栏、日期和紧跟的说明框；其余导语挪到目录之后
  - 图片居中并编号“图 N”（md 里已写“图 N”的不重复加）；页眉（标题 / 副标题）+ 页脚“第 X 页 / 共 Y 页”
  - --toc 时加目录：条目直接写进文件；本机有 LibreOffice 时先排一遍版填上页码，
    没有时只列标题。Word 打开时会问“是否更新域”，点“是”按 Word 的分页校正页码；
    加 --word 则直接调用本机 Microsoft Word 生成好（Word 可能弹权限框，需要点允许）

依赖：pandoc ≥ 3（brew install pandoc），Python 标准库即可；LibreOffice（可选，只用来算目录页码）。
"""
import argparse
import copy
import io
import math
import platform
import re
import shutil
import subprocess
import tempfile
import unicodedata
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


CJK = re.compile(r'[　-〿㐀-鿿＀-￯]')
PROTECTED = re.compile(r'(`[^`\n]*`|\$[^$\n]*\$|\]\([^)\n]*\)|\{[^}\n]*\}|<[^>\n]*>)')


def cjk_quotes(body):
    """中文行里的英文直引号 "…" 换成成对的弯引号 “…”。pandoc 的智能引号紧挨汉字时常判反方向（显示成 ”…“）。
    只处理引号个数为偶数的行；代码、公式、链接地址不动。"""
    out, in_code = [], False
    for line in body.split('\n'):
        if line.lstrip().startswith('```'):
            in_code = not in_code
        if in_code or '"' not in line or not CJK.search(line):
            out.append(line)
            continue
        parts = PROTECTED.split(line)
        if sum(p.count('"') for p in parts[::2]) % 2:
            out.append(line)
            continue
        opening = [True]

        def swap(_):
            ch = '“' if opening[0] else '”'
            opening[0] = not opening[0]
            return ch
        out.append(''.join(re.sub('"', swap, p) if i % 2 == 0 else p for i, p in enumerate(parts)))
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


SUBTITLE_LINE = re.compile(r'^(\*\*|__)?——\s*(.+?)\s*(?:\*\*|__)?$')


def yaml_str(s):
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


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
            if not subtitle:                        # 标题下一段单独一行“**——副标题**”也算副标题
                para, sep, after = body.lstrip('\n').partition('\n\n')
                m = SUBTITLE_LINE.match(para.strip())
                if m and '\n' not in para.strip():
                    subtitle, body = m.group(2), after
            shift = bool(heading_levels(body)) and min(heading_levels(body)) >= 2
            meta = f'title: {yaml_str(title)}\n' + (f'subtitle: {yaml_str(subtitle)}\n' if subtitle else '')
            yaml = '---\n' + meta + (yaml[4:] if yaml else '---\n')
    body = re.sub(r'(?m)^(---|\*\*\*|___)\s*$', '', body)      # Word 里不需要水平分隔线，靠标题分层
    body = convert_scripts(body)
    body = cjk_quotes(body)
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
        block = re.sub(r"<w:i ?/>\s*|<w:iCs ?/>\s*|<w:b ?/>\s*|<w:bCs ?/>\s*", "", block)    # 中文不用斜体；一律加粗
        block = re.sub(r"<w:rFonts[^>]*/>", HEAD_RFONTS + "<w:b /><w:bCs />", block)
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
    <w:rPr>{rfonts("Consolas", BODY_EA)}{sz(17)}</w:rPr>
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
               '<w:pPrDefault><w:pPr><w:widowControl /><w:spacing w:after="80" w:line="312" w:lineRule="auto" />', s)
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
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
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
RPR_ORDER = ("rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof snapToGrid vanish "
             "webHidden color spacing w kern position sz szCs highlight u effect bdr shd fitText vertAlign rtl cs em lang "
             "eastAsianLayout specVanish oMath").split()
SECT_ORDER = ("headerReference footerReference footnotePr endnotePr type pgSz pgMar paperSrc pgBorders lnNumType pgNumType "
              "cols formProt vAlign noEndnote titlePg textDirection bidi rtlGutter docGrid printerSettings").split()


def w(tag):
    return f"{{{W_NS}}}{tag}"


def m(tag):
    return f"{{{M_NS}}}{tag}"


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


def set_spacing(p, rule="auto", **kw):
    sp = ppr(p).find(w("spacing"))
    if sp is None:
        sp = put(ppr(p), "spacing", PPR_ORDER)
    for k, v in kw.items():
        sp.set(w(k), str(v))
    if "line" in kw:
        sp.set(w("lineRule"), rule)


def text_of(el):
    return "".join(t.text or "" for t in el.iter(w("t")))


def is_code_run(r):
    rs = r.find(f"{w('rPr')}/{w('rStyle')}")
    return rs is not None and rs.get(w("val")) == "VerbatimChar"


def char_em(ch, code=False):
    """按 Times New Roman / 宋体 / Consolas 估算一个字符的显示宽度（单位：字号 em）。"""
    o = ord(ch)
    if code and o < 128:
        return 0.56                                 # Consolas 等宽，每字约 0.55 em
    if ch == " ":
        return 0.25
    if "A" <= ch <= "Z":
        return 0.66
    if o < 128:
        return 0.5
    if 0x2E80 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF or 0xFF00 <= o <= 0xFFEF or 0x3000 <= o <= 0x303F:
        return 1.0
    return 0.6


def em_width(s):
    return sum(char_em(ch) for ch in s)


def para_metrics(p):
    """段落总宽度和最长不可断西文片段的宽度（em）；行内代码按 Consolas 算。"""
    total = longest = cur = 0.0
    for r in p.iter(w("r")):
        code = is_code_run(r)
        for ch in text_of(r):
            x = char_em(ch, code)
            total += x
            if "\x21" <= ch <= "\x7e" or ch in "−±×·":     # 1.49×10⁻⁶、[−2,850.7, 这类片段中间不该断行
                cur += x
                longest = max(longest, cur)
            else:
                cur = 0.0
    return total, longest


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
    width = [width[c] for c in range(n)]
    # 每列不低于最长英文词宽：不够的列补足，差额按各列富余（宽度 − 最小宽度）比例从所有列里扣
    if sum(minw) >= total:
        return [x * total / sum(minw) for x in minw]
    width = [max(x, mw) for x, mw in zip(width, minw)]
    over = sum(width) - total
    slack = [x - mw for x, mw in zip(width, minw)]
    return [x - over * sl / sum(slack) if sum(slack) > 0 else x for x, sl in zip(width, slack)]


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


def math_size(p, half_points):
    """图注、表格、标题里的公式跟周围文字同样大（不写时 LibreOffice 等按正文字号排）。"""
    for mr in p.iter(m("r")):
        rpr = mr.find(w("rPr"))
        if rpr is None:
            rpr = ET.Element(w("rPr"))
            mr.insert(1 if mr.find(m("rPr")) is not None else 0, rpr)
        put(rpr, "sz", RPR_ORDER, {"val": half_points})
        put(rpr, "szCs", RPR_ORDER, {"val": half_points})


def format_table(tbl):
    rows = tbl.findall(w("tr"))
    grid = tbl.find(w("tblGrid")).findall(w("gridCol"))
    ncols = len(grid)
    cells = [tr.findall(w("tc")) for tr in rows]
    if not all(len(r) == ncols for r in cells):            # 有合并单元格：保持 pandoc 原样
        return False
    paras = [[[text_of(p) for p in tc.iter(w("p"))] or [""] for tc in r] for r in cells]
    metrics = [[[para_metrics(p) for p in tc.iter(w("p"))] or [(0.0, 0.0)] for tc in r] for r in cells]
    body = paras[1:] or paras
    body_m = metrics[1:] or metrics

    need = [max(x for r in metrics for x, _ in r[c]) * TABLE_EM + CELL_PAD for c in range(ncols)]
    minw = [max(t for r in metrics for _, t in r[c]) * TABLE_EM + CELL_PAD for c in range(ncols)]
    # 表头尽量不折行（最多按 8 个字宽保底）；较长的表头允许在空格处折。表头是粗体，宽度多留 10%
    def head_em(text):
        whole = em_width(text)
        parts = max((em_width(t) for t in text.split()), default=0)
        return min(whole if whole <= 5 else parts, 8) * 1.1
    minw = [max(mw, head_em(" ".join(paras[0][c])) * TABLE_EM + CELL_PAD) for c, mw in enumerate(minw)]
    weight = [sum(sum(x for x, _ in r[c]) for r in body_m) / max(len(body_m), 1) + 1 for c in range(ncols)]
    # 内容很少的小表不必拉满版心：按内容宽度放宽 30%，至少 60% 版心，居中
    table_w = TEXT_W if sum(need) >= 0.6 * TEXT_W else int(max(sum(need) * 1.3, 0.6 * TEXT_W))
    widths = [int(x) for x in allocate(need, minw, weight, table_w)]
    widths[widths.index(max(widths))] += table_w - sum(widths)
    for g, x in zip(grid, widths):
        g.set(w("w"), str(x))
    tblPr = tbl.find(w("tblPr"))
    put(tblPr, "tblW", TBLPR_ORDER, {"w": table_w, "type": "dxa"})
    if table_w < TEXT_W:
        put(tblPr, "jc", TBLPR_ORDER, {"val": "center"})
    put(tblPr, "tblLayout", TBLPR_ORDER, {"type": "fixed"})

    # 数字列居中（第一列是行名，始终左对齐）
    numeric = [c > 0 and sum(bool(NUMERIC.match("".join(r[c]))) for r in body) >= 0.7 * len(body)
               and max(em_width("".join(r[c])) for r in body) <= 14 for c in range(ncols)]

    # 估算表高：小表整表不跨页，大表只保证表头不孤悬页底；长表跨页时重复表头
    lines = [max(max(1, math.ceil(x * TABLE_EM / max(widths[c] - CELL_PAD, 1))) for c in range(ncols) for x, _ in r[c]) for r in metrics]
    height_pt = sum(n * 13 + 4 for n in lines)
    keep_rows = len(rows) - 1 if height_pt < 200 else min(2, len(rows) - 1)

    for i, (tr, r) in enumerate(zip(rows, cells)):
        put(first_child(tr, "trPr"), "cantSplit", ["cantSplit"])
        for c, tc in enumerate(r):
            tcPr = first_child(tc, "tcPr")
            put(tcPr, "tcW", TCPR_ORDER, {"w": widths[c], "type": "dxa"})
            if i > 0:
                put(tcPr, "vAlign", TCPR_ORDER, {"val": "center"})
            for p in tc.iter(w("p")):
                # 最小行距而不是 auto：auto 按字体算行高，纯西文格和中文格高度不同，同一行看起来错位
                set_spacing(p, rule="atLeast", before=24, after=24, line=270)
                put(ppr(p), "jc", PPR_ORDER, {"val": "center" if numeric[c] else "left"})
                math_size(p, 19)
                if i < keep_rows:
                    put(ppr(p), "keepNext", PPR_ORDER)
    return True


CAPTION_NUM = re.compile(r"\s*图\s*(\d+)[　\s:：.、]*")


def split_run(r, k):
    """把只有一个 w:t 的 run 在第 k 个字符处拆成两个，返回后一个（由调用方插到原 run 后面）。"""
    t = r.find(w("t"))
    tail = copy.deepcopy(r)
    tail.find(w("t")).text = t.text[k:]
    t.text = t.text[:k]
    for el in (t, tail.find(w("t"))):
        el.set(XML_SPACE, "preserve")
    return tail


def bold_prefix(p, n):
    """把段落开头 n 个字符设为加粗（跨 run 时在边界处拆开）。"""
    kids = list(p)
    for r in kids:
        if local(r) != "r" or r.find(w("t")) is None or n <= 0:
            continue
        t = r.find(w("t"))
        if len(t.text or "") > n and [c for c in r if local(c) != "rPr"] == [t]:
            tail = split_run(r, n)
            p.insert(list(p).index(r) + 1, tail)
        rpr = first_child(r, "rPr")
        put(rpr, "b", RPR_ORDER)
        put(rpr, "bCs", RPR_ORDER)
        n -= len(t.text or "")


def number_captions(body):
    """图注编号“图 N”。md 里已经自己写了“图 N”的不再重复加，只把编号加粗；编号对不上时提醒。"""
    n = 0
    for p in body.iter(w("p")):
        if style_of(p) != "ImageCaption":
            continue
        n += 1
        mt = CAPTION_NUM.match(text_of(p))
        if mt and re.match(r"\s*图\s*\d", text_of(p)):
            if int(mt.group(1)) != n:
                print(f"  提醒：第 {n} 张图的图注写的是“图 {mt.group(1)}”，与顺序不一致（未改动）")
            bold_prefix(p, mt.end())
            continue
        r = ET.Element(w("r"))
        rpr = ET.SubElement(r, w("rPr"))
        ET.SubElement(rpr, w("b"))
        ET.SubElement(rpr, w("bCs"))
        t = ET.SubElement(r, w("t"), {XML_SPACE: "preserve"})
        t.text = f"图 {n}　"
        p.insert(1, r)
    return n


HEADING_SIZE = {"Heading1": 32, "Heading2": 26, "Heading3": 23, "Heading4": 22}


def format_heading_math(body):
    for p in body.findall(w("p")):
        if style_of(p) in HEADING_SIZE and p.find(m("oMath")) is not None:
            math_size(p, HEADING_SIZE[style_of(p)])


def format_captions(body):
    """一行放得下的图注 / 表题居中；放不下的两端对齐、左右各缩 1 cm，免得每行各自居中参差不齐。公式缩到图注字号。"""
    for p in body.iter(w("p")):
        if style_of(p) not in ("ImageCaption", "TableCaption"):
            continue
        math_size(p, 19)
        if em_width(text_of(p)) * 190 > TEXT_W - 400:
            put(ppr(p), "ind", PPR_ORDER, {"left": 567, "right": 567})
            put(ppr(p), "jc", PPR_ORDER, {"val": "both"})


LONG_ASCII = re.compile(r"https?://|[\x21-\x7e]{25,}")
NO_REALIGN = ("Title", "Subtitle", "Author", "Date", "ImageCaption", "TableCaption", "CaptionedFigure", "SourceCode", "TOCHeading")


def left_align_long_code(body):
    """段落里有很长的行内代码（路径）、网址或很长的连续西文时改为左对齐，否则两端对齐会把这一行的字距拉得很开。"""
    for p in body.iter(w("p")):
        jc = p.find(f"{w('pPr')}/{w('jc')}")
        if style_of(p) in NO_REALIGN or style_of(p).startswith("Heading") or (jc is not None and jc.get(w("val")) == "center"):
            continue
        long_code = any(is_code_run(r) and len(text_of(r)) >= 18 for r in p.iter(w("r")))
        if long_code or LONG_ASCII.search(text_of(p)):
            put(ppr(p), "jc", PPR_ORDER, {"val": "left"})


def shade_inline_code(body):
    """行内代码加浅灰底（代码块本身已有底色，不再加）。"""
    for p in body.iter(w("p")):
        if style_of(p) == "SourceCode":
            continue
        for r in p.iter(w("r")):
            if is_code_run(r):
                put(first_child(r, "rPr"), "shd", RPR_ORDER, {"val": "clear", "color": "auto", "fill": "EFEFEF"})


DASH_TOKEN = re.compile(r"[0-9A-Za-z.,%]*–[0-9A-Za-z.,%]*")


def para_font(p):
    return HEAD_FONT if style_of(p).startswith(("Heading", "Title", "Subtitle", "TOC")) else BODY_FONT


def latin_space_font(body):
    """中文后面紧跟“ 7 ”这种西文时，LibreOffice / WPS 把开头的空格归到中文、按宋体排成半个字宽，
    “把␣7 个”的空隙就比别处大一倍。给这种空格指定东亚字体也用西文字体；Word 对 ASCII 字符本来就只用西文字体，不受影响。"""
    for p in body.iter(w("p")):
        font = para_font(p)
        for parent in [p] + p.findall(w("hyperlink")):
            for r in list(parent.findall(w("r"))):
                t = r.find(w("t"))
                text = (t.text or "") if t is not None else ""
                if " " not in text or is_code_run(r) or [c for c in r if local(c) != "rPr"] != [t]:
                    continue
                rf = r.find(f"{w('rPr')}/{w('rFonts')}")
                if not text.isascii() or (rf is not None and rf.get(w("hint"))):
                    # 含中文或 →、≈ 等：只把开头的空格拆成单独的 run
                    lead = len(text) - len(text.lstrip(" "))
                    if not lead or lead == len(text):
                        continue
                    parent.insert(list(parent).index(r) + 1, split_run(r, lead))
                rf = r.find(f"{w('rPr')}/{w('rFonts')}")
                if rf is None:
                    rf = put(first_child(r, "rPr"), "rFonts", RPR_ORDER)
                rf.attrib.pop(w("hint"), None)
                rf.set(w("eastAsia"), font)


def narrow_en_dash(body):
    """“E1–E7”“0.50–0.56”里的 en dash：pandoc 给含中文的 run 加了 hint=eastAsia，dash 会按宋体显示成全角。
    把整个“字母数字–字母数字”片段拆成一个西文 run（只拆 dash 的话 LibreOffice 会在 dash 前断行）。中文引号等仍按中文显示。"""
    for p in body.iter(w("p")):
        font = para_font(p)
        for parent in [p] + p.findall(w("hyperlink")):
            for r in list(parent.findall(w("r"))):
                rf = r.find(f"{w('rPr')}/{w('rFonts')}")
                t = r.find(w("t"))
                if rf is None or rf.get(w("hint")) != "eastAsia" or t is None or len(r) != 2 or "–" not in (t.text or ""):
                    continue
                s = t.text
                spans = [mt.span() for mt in DASH_TOKEN.finditer(s) if re.search(r"[0-9A-Za-z]", mt.group())]
                if not spans:
                    continue
                pieces, last = [], 0
                for a, b in spans:
                    pieces += [(s[last:a], False), (s[a:b], True)]
                    last = b
                pieces.append((s[last:], False))
                at = list(parent).index(r)
                parent.remove(r)
                for text, latin in pieces:
                    if not text:
                        continue
                    nr = copy.deepcopy(r)
                    nr.find(w("t")).text = text
                    nr.find(w("t")).set(XML_SPACE, "preserve")
                    if latin:
                        f = nr.find(f"{w('rPr')}/{w('rFonts')}")
                        f.attrib.clear()
                        for k in ("ascii", "hAnsi", "eastAsia", "cs"):
                            f.set(w(k), font)
                    parent.insert(at, nr)
                    at += 1


def space_around_tables(body):
    kids = list(body)
    for i, el in enumerate(kids):
        if local(el) != "tbl":
            continue
        prev = kids[i - 1] if i > 0 else None
        nxt = kids[i + 1] if i + 1 < len(kids) else None
        if prev is not None and local(prev) == "p" and not style_of(prev).startswith("Heading"):
            set_spacing(prev, after=120)
            # 以冒号结尾的引导语跟表放在一页；太长的引导语不绑，免得整块挪页留下大片空白
            if text_of(prev).rstrip().endswith(("：", ":")) and em_width(text_of(prev)) * 220 <= 2 * TEXT_W:
                put(ppr(prev), "keepNext", PPR_ORDER)
        if nxt is not None and local(nxt) == "p" and not style_of(nxt).startswith("Heading"):
            set_spacing(nxt, before=180)


COVER_STYLES = ("Title", "Subtitle", "Author", "Date", "Abstract")


def is_callout(el):
    st = el.find(f"{w('tblPr')}/{w('tblStyle')}")
    return local(el) == "tbl" and st is not None and st.get(w("val")) == "CalloutTable"


def break_title(body):
    """标题一行放不下、又有“｜”分隔时，在“｜”处换行，免得第二行只剩一两个字。"""
    p = next((el for el in body if local(el) == "p" and style_of(el) == "Title"), None)
    if p is None or em_width(text_of(p)) * 440 <= TEXT_W:
        return
    for r in p.findall(w("r")):
        t = r.find(w("t"))
        if t is not None and "｜" in (t.text or ""):
            head, _, rest = t.text.partition("｜")
            t.text = head
            br = ET.Element(w("br"))
            t2 = ET.Element(w("t"), {XML_SPACE: "preserve"})
            t2.text = rest
            i = list(r).index(t)
            r.insert(i + 1, br)
            r.insert(i + 2, t2)
            return


def arrange_cover(body):
    """封面只放标题、副标题、姓名栏、日期和紧跟其后的说明框；第一个一级标题之前的其他内容（导语、表格）
    挪到目录之后另起一页。目录放在封面之后，正文另起一页。"""
    kids = list(body)
    first_h1 = next((el for el in kids if local(el) == "p" and style_of(el) == "Heading1"), None)
    if first_h1 is None:
        return
    sdt = body.find(w("sdt"))
    if sdt is not None:
        body.remove(sdt)
    cover, preface = [], []
    for el in list(body)[: list(body).index(first_h1)]:
        if local(el) not in ("p", "tbl"):
            continue
        name_line = local(el) == "p" and text_of(el).startswith(("姓名", "学号", "小组"))
        if not preface and ((local(el) == "p" and style_of(el) in COVER_STYLES) or name_line or is_callout(el)):
            cover.append(el)
            if name_line:
                put(ppr(el), "jc", PPR_ORDER, {"val": "center"})
                set_spacing(el, before=900, after=900)
        else:
            preface.append(el)
    for prev, el in zip(cover, cover[1:]):                    # 封面说明框和上面的日期隔开
        if is_callout(el) and local(prev) == "p":
            set_spacing(prev, after=720)
    for el in preface:
        body.remove(el)
    at = list(body).index(first_h1)
    for el in ([sdt] if sdt is not None else []) + preface:   # 目录标题样式自带分页
        body.insert(at, el)
        at += 1
    if preface:
        first = preface[0]
        if local(first) != "p":
            first = ET.Element(w("p"))
            put(ppr(first), "spacing", PPR_ORDER, {"before": 0, "after": 0, "line": 20, "lineRule": "exact"})
            body.insert(list(body).index(preface[0]), first)
        put(ppr(first), "pageBreakBefore", PPR_ORDER)
    else:
        put(ppr(first_h1), "pageBreakBefore", PPR_ORDER)


def xml_escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def run_xml(text):
    return f'<w:r><w:t xml:space="preserve">{xml_escape(text)}</w:t></w:r>'


def field_xml(code):
    return (f'<w:r><w:fldChar w:fldCharType="begin" /></w:r><w:r><w:instrText xml:space="preserve"> {code} </w:instrText></w:r>'
            '<w:r><w:fldChar w:fldCharType="separate" /></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end" /></w:r>')


def add_header_footer(files, sect, title, subtitle):
    """页眉：左标题右副标题；页脚：第 X 页 / 共 Y 页。封面用空白的首页页眉页脚（titlePg），
    显式写出来，否则 LibreOffice / WPS 会在封面顶上画一条页眉横线。"""
    head = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:{{tag}} xmlns:w="{W_NS}" xmlns:r="{R_NS}">'
    parts = {
        "header1": head.format(tag="hdr") + '<w:p><w:pPr><w:pStyle w:val="Header" /></w:pPr>'
                   + run_xml(title) + "<w:r><w:tab /></w:r>" + run_xml(subtitle) + "</w:p></w:hdr>",
        "footer1": head.format(tag="ftr") + '<w:p><w:pPr><w:pStyle w:val="Footer" /></w:pPr>'
                   + run_xml("第 ") + field_xml("PAGE") + run_xml(" 页 / 共 ") + field_xml("NUMPAGES") + run_xml(" 页") + "</w:p></w:ftr>",
        "header2": head.format(tag="hdr") + "<w:p /></w:hdr>",
        "footer2": head.format(tag="ftr") + "<w:p /></w:ftr>",
    }
    rels = files["word/_rels/document.xml.rels"].decode("utf-8")
    ct = files["[Content_Types].xml"].decode("utf-8")
    for name, xml in parts.items():
        kind = name[:6]
        files[f"word/{name}.xml"] = xml.encode("utf-8")
        rels = rels.replace("</Relationships>", f'<Relationship Id="rId_{name}" Type="{R_NS}/{kind}" Target="{name}.xml" /></Relationships>')
        ct = ct.replace("</Types>", f'<Override PartName="/word/{name}.xml" '
                        f'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{kind}+xml" /></Types>')
    files["word/_rels/document.xml.rels"] = rels.encode("utf-8")
    files["[Content_Types].xml"] = ct.encode("utf-8")
    for tag, typ, name in (("footerReference", "first", "footer2"), ("footerReference", "default", "footer1"),
                           ("headerReference", "first", "header2"), ("headerReference", "default", "header1")):
        sect.insert(0, ET.Element(w(tag), {w("type"): typ, f"{{{R_NS}}}id": f"rId_{name}"}))
    put(sect, "titlePg", SECT_ORDER)


# ---------- 4. 目录 ----------
def toc_run(parent, **kw):
    r = ET.SubElement(parent, w("r"))
    if "fld" in kw:
        ET.SubElement(r, w("fldChar"), {w("fldCharType"): kw["fld"]})
    elif "instr" in kw:
        ET.SubElement(r, w("instrText"), {XML_SPACE: "preserve"}).text = f" {kw['instr']} "
    elif "tab" in kw:
        ET.SubElement(r, w("tab"))
    else:
        ET.SubElement(r, w("t"), {XML_SPACE: "preserve"}).text = kw["text"]
    return r


def build_toc(body):
    """pandoc 的 --toc 只写一个空的 TOC 域，靠 Word 打开时更新；LibreOffice、WPS、Word 受保护视图里都是空白。
    这里把一、二级标题直接写成目录条目（每条带 PAGEREF 域，Word 更新域后页码自动校正）。
    返回 [(标题段落, 页码 run 列表, 页码文字元素)]，页码先放占位。"""
    sdt = body.find(w("sdt"))
    if sdt is None:
        return []
    content = sdt.find(w("sdtContent"))
    old = [p for p in content.findall(w("p")) if style_of(p) != "TOCHeading"]
    instr = next((t.text for p in old for t in p.iter(w("instrText"))), 'TOC \\o "1-2" \\h \\z \\u').strip()
    for p in old:
        content.remove(p)
    heads = [p for p in body.findall(w("p")) if style_of(p) in ("Heading1", "Heading2")]
    if not heads:
        return []
    next_id = max([int(b.get(w("id"))) for b in body.iter(w("bookmarkStart"))] + [0]) + 1000
    entries = []
    for i, h in enumerate(heads):
        name = f"_Toc{900000001 + i}"
        start = ET.Element(w("bookmarkStart"), {w("id"): str(next_id + i), w("name"): name})
        h.insert(1 if h.find(w("pPr")) is not None else 0, start)
        h.append(ET.Element(w("bookmarkEnd"), {w("id"): str(next_id + i)}))
        p = ET.SubElement(content, w("p"))
        put(ppr(p), "pStyle", PPR_ORDER, {"val": "TOC1" if style_of(h) == "Heading1" else "TOC2"})
        if i == 0:
            toc_run(p, fld="begin")
            toc_run(p, instr=instr)
            toc_run(p, fld="separate")
        link = None
        for el in h:                                 # 标题文字（公式放在超链接外面）
            if local(el) == "r" and el.find(w("t")) is not None and el.find(w("footnoteReference")) is None:
                if link is None:
                    link = ET.SubElement(p, w("hyperlink"), {w("anchor"): name, w("history"): "1"})
                link.append(copy.deepcopy(el))
            elif el.tag == m("oMath"):
                p.append(copy.deepcopy(el))
                link = None
        if link is None:
            link = ET.SubElement(p, w("hyperlink"), {w("anchor"): name, w("history"): "1"})
        page_runs = [toc_run(link, tab=1), toc_run(link, fld="begin"), toc_run(link, instr=f"PAGEREF {name} \\h"),
                     toc_run(link, fld="separate")]
        num = toc_run(link, text="99")
        page_runs += [num, toc_run(link, fld="end")]
        math_size(p, 22)
        entries.append((h, link, page_runs, num.find(w("t"))))
        if i == len(heads) - 1:
            toc_run(p, fld="end")
    return entries


def find_soffice():
    for c in (shutil.which("soffice"), shutil.which("libreoffice"), "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
        if c and Path(c).exists():
            return c
    return None


def soffice_profile():
    """单独的 LibreOffice 配置目录（不和正在打开的 LibreOffice 冲突）。Mac 上若装了 Word，
    把 Word 自带的宋体、黑体、Consolas 链进来，分页才和 Word 接近（缺这几种字体时 LibreOffice 会多排出好几页）。"""
    prof = Path(tempfile.gettempdir()) / "md2docx-soffice"
    fonts = prof / "user" / "fonts"
    dfonts = WORD_APP / "Contents" / "Resources" / "DFonts"
    if dfonts.is_dir():
        fonts.mkdir(parents=True, exist_ok=True)
        for f in ("Simsun.ttc", "SimHei.ttf", "Consola.ttf", "Consolab.ttf"):
            if (dfonts / f).exists() and not (fonts / f).exists():
                try:
                    (fonts / f).symlink_to(dfonts / f)
                except OSError:
                    pass
    return prof


def norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def heading_key(h):
    """用来在 PDF 里找标题的文字。标题里有公式时只用公式前面的部分（公式在 PDF 里的文字不可靠）。"""
    text = ""
    for el in h:
        if el.tag == m("oMath"):
            return text, False
        if local(el) == "r":
            text += text_of(el)
    return text, True


def heading_pages(docx, keys):
    """用 LibreOffice 把 docx 排一遍版，在 PDF 文字里找每个标题所在的页。返回 (页码列表或 None, 说明)。"""
    soffice, pdftotext = find_soffice(), shutil.which("pdftotext")
    if not soffice or not pdftotext:
        return None, "没找到 LibreOffice / pdftotext"
    work = Path(tempfile.mkdtemp())
    try:
        src = work / "measure.docx"
        shutil.copy(docx, src)
        subprocess.run([soffice, f"-env:UserInstallation={soffice_profile().as_uri()}", "--headless",
                        "--convert-to", "pdf", "--outdir", str(work), str(src)], capture_output=True, timeout=300)
        pdf = work / "measure.pdf"
        if not pdf.exists():
            return None, "LibreOffice 转 PDF 失败"
        text = subprocess.run([pdftotext, "-enc", "UTF-8", str(pdf), "-"], capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError) as e:
        return None, f"LibreOffice 出错（{e}）"
    finally:
        shutil.rmtree(work, ignore_errors=True)
    pages = []                                       # 每页：去掉空白后的全文、行首位置、行尾位置
    for page in text.split("\f"):
        joined, starts, ends = "", set(), set()
        for line in page.split("\n"):
            line = norm(line)
            if line:
                starts.add(len(joined))
                joined += line
                ends.add(len(joined))
        pages.append((joined, starts, ends))

    def find(key, first_page, at_line_end):
        key = norm(key)
        for k in range(first_page, len(pages)):
            joined, starts, ends = pages[k]
            pos = joined.find(key)
            while pos >= 0:
                if pos in starts and (not at_line_end or pos + len(key) in ends):
                    return k
                pos = joined.find(key, pos + 1)
        return None

    # 先按顺序走一遍目录页上的条目，再从目录之后找正文里的标题（标题单独成行）
    k = 0
    for key, _ in keys:
        k = find(key, k, False)
        if k is None:
            return None, f"在排版结果里没找到目录条目“{key}”"
    result = []
    k += 1
    for key, whole in keys:
        k = find(key, k, whole)
        if k is None:
            return None, f"在排版结果里没找到标题“{key}”"
        result.append(k + 1)
    return result, ""


def serialize(root, files, path):
    buf = io.BytesIO()
    ET.ElementTree(root).write(buf, xml_declaration=True, encoding="UTF-8")
    files["word/document.xml"] = buf.getvalue()
    write_zip(path, files)


def postprocess(path, title, subtitle, toc):
    """返回 (表数, 提示框数, 图数, 目录说明)。"""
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
    shade_inline_code(body)
    narrow_en_dash(body)
    latin_space_font(body)
    if title:
        arrange_cover(body)
        break_title(body)
    n_fig = number_captions(body)
    format_captions(body)
    format_heading_math(body)
    if title:
        add_header_footer(files, body.find(w("sectPr")), title, subtitle)

    st = files["word/settings.xml"].decode("utf-8")
    if "<w:compat>" not in st:
        st = st.replace("<w:rsids", '<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15" /></w:compat><w:rsids', 1)
    st = re.sub(r'<w:themeFontLang [^>]*/>', '<w:themeFontLang w:val="en-US" w:eastAsia="zh-CN" />', st)
    files["word/settings.xml"] = st.encode("utf-8")

    toc_note = ""
    entries = build_toc(body) if toc else []
    if entries:
        serialize(root, files, path)                 # 先带占位页码排一遍版，量出每个标题在第几页
        pages, why = heading_pages(path, [heading_key(h) for h, *_ in entries])
        for (h, link, page_runs, num), pg in zip(entries, pages or [None] * len(entries)):
            if pg:
                num.text = str(pg)
            else:
                for r in page_runs:
                    link.remove(r)
        toc_note = ("目录页码由 LibreOffice 排版估算（与 Word 可能差一两页，Word 里更新域即可校正）" if pages
                    else f"目录只列标题，页码在 Word 里更新域后生成（{why}）")
    serialize(root, files, path)
    return n_table, n_callout, n_fig, toc_note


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
        print("  Word 刷新目录失败，保留脚本写好的目录：", getattr(e, "stderr", e))
        return False
    shutil.copy(tmp, path)
    shutil.rmtree(work)
    return True


def request_field_update(path):
    """让 Word 打开时询问是否更新域（点“是”则按 Word 自己的分页校正目录页码）。按 OOXML 顺序插在 compat / rsids 之前。"""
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
        # 不加 -M lang=zh-CN：它会把每个 run 的西文语言也标成中文，数字、英文单词会被从中间断行。
        # 中文语言写在样式的默认值里（w:eastAsia="zh-CN"）就够了。
        cmd = ["pandoc", str(work / "report.md"), "-f", "markdown+lists_without_preceding_blankline", "-o", str(out),
               "--reference-doc", str(work / "reference.docx"), "--resource-path", str(md_path.parent),
               "--lua-filter", str(work / "callout.lua"), "--syntax-highlighting=none"]
        if shift:
            cmd.append("--shift-heading-level-by=-1")
        if toc:
            cmd += ["--toc", "--toc-depth=2", "-M", "toc-title=目录"]
        proc = subprocess.run(cmd, stderr=subprocess.PIPE, text=True)
        if proc.returncode:
            raise SystemExit(proc.stderr)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    n_table, n_callout, n_fig, toc_note = postprocess(out, title, subtitle, toc)
    note = ""
    if toc:
        if word_toc and refresh_toc_with_word(out):
            note = "，目录已用 Word 生成"
        else:
            request_field_update(out)
            note = f"，{toc_note}" if toc_note else ""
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
