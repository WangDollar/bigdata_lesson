# 转 Word 前后的检查清单

转换工具统一用仓库里的 `tools/md2docx.py`，用法见 `tools/README.md`。有的讲自带转换脚本（如第 9 讲的 `src/build_docx.py` 和 `src/reference-zh.docx`），只用于复现那一讲的旧版报告。

**不带 `-o` 时，工具默认输出同名 `.docx`，会覆盖 `report/` 里已有的文件。所以一律先转到 `/tmp`：**

```bash
python tools/md2docx.py lessons/NN-主题/report/<报告>.md --toc \
    -o /tmp/<报告>-试转.docx                       # 加目录
python tools/md2docx.py lessons/NN-主题/report/<报告>.md --toc --chapter-break \
    -o /tmp/<报告>-试转.docx                       # 每个一级标题另起一页
python tools/md2docx.py lessons/NN-主题/report/<报告>.md --toc --word \
    -o /tmp/<报告>-试转.docx                       # 本机有 Microsoft Word 时，直接生成目录页码
```

检查通过、学生看过并同意后，再输出到 `report/`。`report/` 里已经有同名 docx 的，问学生是覆盖还是另存（如加 `_v2`）。

## 转换前：检查 md

- [ ] 有 YAML 头（title / subtitle / author / date）。
- [ ] 第一个一级标题之前只放封面内容：标题和一个简短说明框（`> ...`）。结论放进正文“先说结论”一节，不要堆在封面上。
- [ ] 段首没有大量加粗句子。需要小标题的，改成 `###`。
- [ ] 表格里没有 `<br>`，也没有嵌套列表。嵌套列表改成小表。
- [ ] 宽表首列避免“中文 + 括号 + 行内代码”挤在一起（如 ``近似无惩罚（`C=1e6`）``），窄列容易把右括号 `)` 孤立折到下一行；改用空格隔开（如 `近似无惩罚 C=1e6`）。
- [ ] 中文正文用“”，不用英文直引号 `"`。pandoc 会把中文后面的英文引号多半转成右引号，Word 里显示成 ”假” 这样方向不对。代码块里的引号不用改。
- [ ] 代码块每行不超过约 80 字符，哈希值这类长串单独放一张表。
- [ ] 图片路径都能找到，图注一句话。
- [ ] 一个字的标题改成完整短语，比如“真”改成“什么叫‘真’”。
- [ ] 两个 Unicode 下标不要紧挨着（工具会报错），中间加空格。

可以用下面的命令找出问题行：

```bash
# 代码块外的英文直引号
awk '/^```/{c=!c; next} !c && /"/ {print FNR": "$0}' <报告>.md | head
# 表格内换行
grep -n '<br>' <报告>.md
# 段首加粗
grep -nE '^\*\*[^*]+\*\*' <报告>.md | head
# 代码块里超过 80 字符的行
awk '/^```/{c=!c; next} c && length > 80 {print FNR}' <报告>.md
```

YAML 头里的英文引号是语法的一部分，不用改。有的 awk 按字节计长度，含中文注释的代码行会被多报，逐行看一眼即可。

## 转换后：抽查

1. **数字比对。** 运行：

   ```bash
   python .claude/skills/pbl-coach/scripts/check_numbers.py <报告>.md /tmp/<报告>-试转.docx
   python .claude/skills/pbl-coach/scripts/check_numbers.py <报告>.md /tmp/<报告>-试转.docx --integers
   ```

   默认比对带小数点的数；加 `--integers` 可连样本量、混淆矩阵、非零系数数等整数一并核对（仅忽略目录里的重复标题，若出现页眉/自动图注新增的数字逐条确认即可）。两边应该完全一致。不一致时逐处查原因。

   代码块里的数字也参与比对。一批相关的数字同时“只在 md 里”时，先看是不是整个代码块（比如用代码块画的树图、ASCII 流程图）在 Word 里丢了。第 10 讲 CTG 报告 4.1 节的深度 2 树图就是这样漏掉的。

2. **结构。** 用 `pandoc <报告>.docx -t plain | less`，或解压 `word/document.xml` 检查：目录在不在、图注编号是否连续、表格数和图片数对不对。

3. **抽几个具体单元格。** 挑几个关键数字，在 Word 文本里找到它们，确认上下文对得上。可以挑结论表里的数、自改实验表的一行、设计题的均值 ± 标准差。

4. **版面。** 有 LibreOffice 时，用 `soffice --headless --convert-to pdf` 转成 PDF 再看（若在受限环境或 `$HOME` 不可写时报 `User installation could not be completed`，改为 `HOME=/tmp soffice -env:UserInstallation=file:///tmp/lo-profile --headless --convert-to pdf --outdir /tmp <试转>.docx`）。没有渲染工具，或者渲染失败时，要明确告诉学生：版面（分页、图片大小）没能看到，需要学生打开 Word 看一眼。

5. **目录页码。** 告诉学生第一次打开 Word 时，如果问要不要更新域，选“是”，目录页码就会生成。

## 收尾时告诉学生

- 输出文件在哪。
- 数字比对的结果，比如“两边都是 416 个数，一致”。
- 改过的地方，以及改的原因。
- 没检查到的部分。
- 需要学生处理的事，比如占位符和更新目录域。
- 临时文件清理了没有。Word 里开着的临时副本，提醒学生不保存直接关掉。
