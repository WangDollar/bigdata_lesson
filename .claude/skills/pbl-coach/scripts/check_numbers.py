#!/usr/bin/env python3
"""比对 Markdown 报告和转出来的 Word 里的数字是否一致。只用标准库。

用法：
    python .claude/skills/pbl-coach/scripts/check_numbers.py 报告.md 报告.docx
    python .claude/skills/pbl-coach/scripts/check_numbers.py 报告.md 报告.docx --integers  # 连整数一起比

默认只比带小数点的数（如 0.892、3.12.16），因为整数会混进图号、页码、
章节号等转换时新增的内容。退出码：一致为 0，不一致为 1。
"""
import argparse
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

DECIMAL = re.compile(r"(?<![\w.])\d+(?:\.\d+)+(?![\w.])")
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)*(?![\w.])")
M_TEXT = "{http://schemas.openxmlformats.org/officeDocument/2006/math}t"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NS_TEXT = {W + "t", M_TEXT}
SCRIPT_CHARS = re.compile("([⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺ᵀⁿ₀₁₂₃₄₅₆₇₈₉₊₋ᵢⱼₖₙ])")  # Unicode 上下标


def extract_yaml_cover(text: str) -> tuple[str, str]:
    """提取 YAML 头里会渲染到 Word 封面的字段值，其余头信息剥离，避免 --integers 封面误报。"""
    m = re.match(r"\A---\n(.*?)\n---\n", text, flags=re.S)
    if not m:
        return "", text
    cover_vals = []
    for line in m.group(1).splitlines():
        kv = re.match(r"^\s*(title|subtitle|author|date)\s*:\s*(.+?)\s*$", line)
        if kv:
            val = kv.group(2).strip().strip('"').strip("'")
            cover_vals.append(val)
    return "\n".join(cover_vals) + "\n", text[m.end():]


def md_text(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    cover, body = extract_yaml_cover(text)
    text = cover + body
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)            # 图片：只留图注
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)             # 链接：只留文字
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)               # 注释
    text = SCRIPT_CHARS.sub(r" \1", text)                           # σ²、x₁：和 Word 上下标同样拆开
    return text


def is_toc(el) -> bool:
    """目录（Word 更新过的 sdt 块）里的标题是正文标题的重复，不参与比对。"""
    if el.tag != W + "sdt":
        return False
    gallery = el.find(f"{W}sdtPr/{W}docPartObj/{W}docPartGallery")
    return gallery is not None and "Contents" in (gallery.get(W + "val") or "")


def docx_text(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    parts = []

    def walk(el):
        if is_toc(el):
            return
        if el.tag in (W + "br", W + "cr"):
            parts.append("\n")
        elif el.tag == W + "tab":
            parts.append(" ")
        elif el.tag == W + "r" and el.find(f"{W}rPr/{W}vertAlign") is not None:
            parts.append(" ")                                     # 上下标单独成段，避免和前面的数字粘连
        if el.tag in NS_TEXT and el.text:
            if el.tag == M_TEXT:
                parts.append(" ")                                 # 公式里的每段文字分开，避免 0.1 和 √2 粘成 0.12
            parts.append(el.text)
        for child in el:
            walk(child)
        if el.tag == W + "p":
            parts.append("\n")

    walk(root)
    return SCRIPT_CHARS.sub(r" \1", "".join(parts))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("md", type=Path)
    ap.add_argument("docx", type=Path)
    ap.add_argument("--integers", action="store_true", help="整数也参与比对")
    args = ap.parse_args()

    pat = NUMBER if args.integers else DECIMAL
    a = Counter(pat.findall(md_text(args.md)))
    b = Counter(pat.findall(docx_text(args.docx)))
    only_md, only_docx = a - b, b - a

    kind = "数字" if args.integers else "带小数点的数"
    print(f"md：{sum(a.values())} 个{kind}；docx：{sum(b.values())} 个")
    if not only_md and not only_docx:
        print("一致。")
        return 0
    if only_md:
        print("只在 md 里（或 md 里次数更多）：")
        for k, v in sorted(only_md.items()):
            print(f"  {k} ×{v}")
    if only_docx:
        print("只在 docx 里（或 docx 里次数更多）：")
        for k, v in sorted(only_docx.items()):
            print(f"  {k} ×{v}")
    print("请逐处核对：可能是转换丢字、公式渲染，或者 md 里的链接、注释等不显示的内容。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
