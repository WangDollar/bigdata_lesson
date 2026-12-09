# 健康大数据与智能医学 · 实践课

这是我的 PBL（问题导向学习）课程记录。每讲从工作单里的问题出发，先理解概念和数据，再用对照实验检验自己的判断。仓库按讲整理课程材料、分析代码、图表和作业报告，也记录了我如何逐步把 AI 从“替我做”变成“陪我学”。

**第一次看？** 可以先看[第 11 讲报告](lessons/11-over-fitting/report/第11讲作业_欠拟合与过拟合.md)：它用“模型看起来很好，为什么可能是假的？”串起七个对照实验，并记录了自改实验、评价流程设计和概念复盘。想把这套方法用到自己的作业，可以直接跳到下节。

## AI 陪练学习法 · `pbl-coach`

**学生主导，AI 陪练。** 学生先讲自己的理解、预测和理由；AI 用数据或概念反例核对，一次只推进一步。做实验时先写下预测、定好对照，再看结果；做设计题时先讨论方案，不急着跑。复盘时保留“原来以为……后来发现……”，报告如实区分自己做了什么、AI 帮了什么。教师参考和锁定数据默认不打开。

这套方法从课程开始一路试、一路改，并不是第 11 讲才有。现存记录最早能追溯到第 2 讲：那时我开始自己定白板讲解的主线；后来把“先讨论再运行”“先弄懂概念和数据再做实验”“不提前打开测试集”等做法逐步固定下来。第 11 讲是一份比较完整的实践样例，而不是起点。详见[演进记录](.claude/skills/pbl-coach/references/evolution.md)。

### 怎么用

方法不依赖特定模型或工具。把 [`SKILL.md`](.claude/skills/pbl-coach/SKILL.md) 和本讲工作单交给你常用的 AI 助手，说明要学哪一讲、已经学到哪一步。能读仓库文件的助手可直接打开；不能读文件的，贴入相关内容即可。[配套模板](.claude/skills/pbl-coach/references)按需使用。`.claude/skills/` 是仓库里给 Claude Code 的加载入口，不是使用这套方法的前提。

> 请按 `pbl-coach` 陪我学这一讲。先读工作单，不看教师参考，不跑实验。先让我用自己的话说说：这讲要回答什么问题？

## 课程索引

| 讲次 | 课程材料与运行说明 | 作业 |
| --- | --- | --- |
| 02 | [变量类型与数据类型](lessons/02-data-types) | [作业](lessons/02-data-types/report/第2课理解数据.docx) · [白板讲稿](lessons/02-data-types/report/whiteboard-script.md) |
| 04 | [高维数据与降维（PCA / UMAP）](lessons/04-high-dimension-reduction) | [工作页](lessons/04-high-dimension-reduction/report/高维数据与降维_学生工作页作答.docx) |
| 05 | [统计检验与假设设计](lessons/05-hypothesis-testing) | [作答](lessons/05-hypothesis-testing/report/学生作答.md) |
| 06 | [多重检验校正](lessons/06-multiple-testing) | [报告](lessons/06-multiple-testing/report/第五课作业_多重检验校正.md) |
| 07 | [机器学习基础与朴素贝叶斯](lessons/07-naive-bayes) | [报告](lessons/07-naive-bayes/report/第7讲作业_朴素贝叶斯.docx) |
| 08 | [线性模型、LDA 与 Logistic Regression](lessons/08-linear-models) | 仅课程材料 |
| 09 | [SVM 与 Margin](lessons/09-svm-margin) | [报告](lessons/09-svm-margin/report/第9讲作业_SVM与Margin.md) · [白板讲稿](lessons/09-svm-margin/report/口语稿_白板讲解.md) |
| 10 | [集成学习与 Bootstrapping](lessons/10-ensemble-bootstrap) | [CTG 最终报告](lessons/10-ensemble-bootstrap/report/作业报告_集成学习与Bootstrapping_CTG.md) |
| 11 | [欠拟合与过拟合的识别](lessons/11-over-fitting) | [报告](lessons/11-over-fitting/report/第11讲作业_欠拟合与过拟合.md) |
| 12 | [过拟合的对抗：正则化与验证策略](lessons/12-Regulation) | [报告](lessons/12-Regulation/report/第12讲作业_正则化与验证策略.md) |

索引只列已入库的讲次，按实际授课编号；第 6 讲的报告保留原文件名“第五课”。

## 复现与工具

先读各讲 `README.md`，按本讲说明选数据、装依赖和运行。仓库根目录的通用环境可用以下命令创建；如果某讲有单独的 `requirements.txt`，以该讲说明为准。

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

[`md2docx.py`](tools/md2docx.py) 可把 Markdown 报告转成 Word。下面的示例输出到新文件，不覆盖原报告：

```bash
python tools/md2docx.py 'lessons/11-over-fitting/report/第11讲作业_欠拟合与过拟合.md' \
  --toc -o '第11讲-试转.docx'
```

转换需要 Pandoc；可选用 LibreOffice 估算目录页码，提交前可在 Word 中更新。详见[工具说明](tools/README.md)。

## 目录约定

- `lessons/NN-主题/`：每讲一目录。课程材料通常在 `pbl/` 或本讲根目录；`data/` 放数据及来源说明，`src/` 或 `scripts/` 放代码，`outputs/` 放保留的图表与结果，`notes/` 放学习笔记，`report/` 放报告和讲稿。不是每讲都有所有目录。
- `tools/`：各讲通用工具。`.claude/skills/pbl-coach/`：陪练规则、模板和检查脚本。
- 原始课程材料只读；临时运行结果、缓存、Office 临时文件和整包备份不入库。超过 10 MB 的数据在数据说明中写明来源和获取方式。报告版本优先用 Git 历史管理。
