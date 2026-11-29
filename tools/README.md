# tools

各讲都能用的脚本。从某一讲里抽出来的通用代码放这里。

## md2docx.py：Markdown 报告转 Word

作业报告和讲稿用 Markdown 写，交作业前用它转成排好版的 Word。由第 10 讲的 `src/build_docx.py` 抽出来，去掉了那一讲专用的示意图。

```bash
python tools/md2docx.py lessons/11-xxx/report/作业.md                  # 生成同名 .docx
python tools/md2docx.py 作业.md --toc                                 # 加目录（Word 打开时点“是”更新页码）
python tools/md2docx.py 作业.md --toc --word                          # 用本机 Word 直接把目录页码生成好
python tools/md2docx.py 作业.md -o 提交/作业.docx --chapter-break      # 指定输出；每个一级标题另起一页
python tools/md2docx.py a.md b.md                                     # 一次转多个
```

依赖：`pandoc` ≥ 3（`brew install pandoc`），只用 Python 标准库。

**标题写法（二选一）**

```markdown
---
title: "一片森林凭什么比一棵树稳"
subtitle: "第 10 讲作业　在 282 段胎心监护录音上检验集成学习"
author: "姓名：________　　学号：________"
---
```

或者第一行写 `# 标题 —— 副标题`，其余标题从 `##` 开始（会自动升一级）。

**排版效果**

- 正文宋体 + Times New Roman，标题黑体、全黑色，A4
- 第一个一级标题之前的内容（标题、姓名栏、说明框）单独做封面；页眉写标题和副标题，页脚写“第 X 页 / 共 Y 页”
- 表格：三线表，按内容自动分列宽，数字列居中，小表不跨页，长表跨页时重复表头
- 引用块 `> ...` 变成左侧蓝条的提示框，适合写“说明”“我的追问”
- 图片居中，图注自动编号“图 N”
- σ²、x₁ 这类 Unicode 上下标换成 Word 真上下标；`$...$` 公式转成 Word 公式

**注意**

- 两个下标紧挨着（如 `x₁₂` 后面再跟 `₃`）会被当成删除线，脚本会报错提醒，中间加个空格即可。
- 有合并单元格的表格保持 pandoc 原样，不做列宽调整。
- 转完对照 md 通读一遍 docx，确认数字和文字没变。

已用第 5、6、9、10 讲的报告测过。
