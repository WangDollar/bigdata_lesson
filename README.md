# 健康大数据与智能医学 · 实践课

这门课每讲是一次 PBL：老师给工作单、数据和实验脚本，学生自学概念、跑对照实验、写作业报告，再到翻转课堂上讲、被追问。这个仓库按讲存放课程材料、我的分析代码和作业报告。

## 课程进度

| 讲 | 主题 | 目录 | 作业报告 | 状态 |
|---|---|---|---|---|
| 2 | 变量类型与数据类型 | [`02-data-types`](lessons/02-data-types) | [第2课理解数据.docx](lessons/02-data-types/report/第2课理解数据.docx) | ✅ |
| 4 | 高维数据与降维（PCA / UMAP） | [`04-high-dimension-reduction`](lessons/04-high-dimension-reduction) | [学生工作页作答.docx](lessons/04-high-dimension-reduction/report/高维数据与降维_学生工作页作答.docx) | ✅ |
| 5 | 统计检验与假设设计 | [`05-hypothesis-testing`](lessons/05-hypothesis-testing) | [学生作答.md](lessons/05-hypothesis-testing/report/学生作答.md) | ✅ |
| 6 | 多重检验校正 | [`06-multiple-testing`](lessons/06-multiple-testing) | [第五课作业_多重检验校正.md](lessons/06-multiple-testing/report/第五课作业_多重检验校正.md) | ✅ |
| 7 | 机器学习基础与朴素贝叶斯 | [`07-naive-bayes`](lessons/07-naive-bayes) | [第7讲作业_朴素贝叶斯.docx](lessons/07-naive-bayes/report/第7讲作业_朴素贝叶斯.docx) | ✅ |
| 8 | 线性模型、LDA 与 Logistic Regression | [`08-linear-models`](lessons/08-linear-models) | — | ⚠️ 只有课程材料 |
| 9 | SVM 与 Margin | [`09-svm-margin`](lessons/09-svm-margin) | [第9讲作业_SVM与Margin.md](lessons/09-svm-margin/report/第9讲作业_SVM与Margin.md) | ✅ |
| 10 | 集成学习与 Bootstrapping | [`10-ensemble-bootstrap`](lessons/10-ensemble-bootstrap) | [CTG 报告（最终版）](lessons/10-ensemble-bootstrap/report/作业报告_集成学习与Bootstrapping_CTG.md) | ✅ |
| 11 | 欠拟合与过拟合的识别 | [`11-over-fitting`](lessons/11-over-fitting) | [第11讲作业_欠拟合与过拟合.md](lessons/11-over-fitting/report/第11讲作业_欠拟合与过拟合.md) | ✅ |

> 讲次编号按实际上课顺序（老师少上了一节，和 plan.docx 大纲编号不完全对应）。第 6 讲的报告文件名沿用当时的“第五课”。

**推荐先看第 11 讲**：报告按“模型看起来很好，为什么可能是假的？”一条主线，把 E1–E7 七个对照实验串起来，另外有一个自改实验（改 E4 的筛选特征数 k）、一套嵌套交叉验证的评价流程（Q8），以及用自己原话写的概念小结表。

## 用 Claude 学一讲：`pbl-coach`

[`.claude/skills/pbl-coach/`](.claude/skills/pbl-coach/SKILL.md) 是从第 11 讲的学习对话里整理出来的 Claude Code skill，做法是**学生主导、AI 陪练**：

- 学生先讲自己的理解，AI 用本讲数据里的实际数字去核对、纠正；
- 每个实验先写预测再运行，一次只改一个条件、要有对照；
- 设计题先讨论，不直接给答案；
- 概念小结用学生自己的原话，记下“原来以为……，后来改成……”；
- 报告如实写 AI 做了什么，最后转 Word 并抽查数字。

用法：在仓库根目录打开 Claude Code，说“带我学第 12 讲”“复习第 9 讲”“帮我准备翻转课堂汇报”之类的话即可触发。各阶段的问法、实验对照表、概念小结表、报告大纲等模板在 [`references/`](.claude/skills/pbl-coach/references)。

## 工具

[`tools/md2docx.py`](tools/md2docx.py)：把 Markdown 作业报告转成排好版的 Word（封面、目录带页码、三线表、图注编号、页眉页脚），详见 [`tools/README.md`](tools/README.md)。

```bash
python tools/md2docx.py lessons/11-over-fitting/report/第11讲作业_欠拟合与过拟合.md --toc
```

需要 `pandoc` ≥ 3；装了 LibreOffice 时会顺带算好目录页码。

## 每讲目录结构

```
lessons/NN-主题/
├── README.md        # 本讲说明、数据来源、怎么运行
├── pbl/             # 课堂材料：工作单、教师参考、slides、实验设计（第 11 讲起直接放在本讲根目录）
├── data/            # 数据 + data/README.md（大文件不入库）
├── src/             # 我的分析脚本、notebook
├── notes/           # 学习日志、概念小结草稿
├── outputs/
│   ├── figures/     # 生成的图
│   └── results/     # 生成的表 / json
└── report/          # 作业报告（md / docx / pdf）
```

## 约定

- 一讲一个目录，命名 `NN-英文短名`，两位数编号保证排序正常。
- 老师给的课程材料只读不改，自己的代码和结果放 `src/`、`outputs/`、`notes/`、`report/`。
- 只提交原件和代码；`.zip` 打包件、`__pycache__`、日志、Office 临时文件不入库。第 11 讲课程脚本的运行结果写到根目录 `.tmp/`，也不入库。
- 超过 10MB 的数据不入库，写在 `data/README.md` 里说明来源和获取方式。
- 报告的不同版本用 git 管理，不要再存 `-v2`、`_修订版` 副本。
- commit 信息格式：`[L09] 导入 SVM 作业报告`。

## 环境

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

各讲如有额外依赖，见该讲的 `requirements.txt`。
