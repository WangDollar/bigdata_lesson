# 第 12 讲　过拟合的对抗：正则化与验证策略

能否凭内部高分判断模型会在新患者中稳定工作？本讲沿课件主线自学正则化（L1、L2、Elastic Net、正则化强度）和验证策略（交叉验证选参、嵌套交叉验证、报告证据、外部验证），在乳腺肿块数据上运行 E1–E3，最后设计一个小样本高维数据的验证方案。

- [启动课件](slides/regularization-validation-pbl.pptx)给出概念主线和探究问题。读第 11 页的结果前，先完成工作单的初始判断。报告以自己运行得到的数字为准。
- [学生工作单](student-worksheet.md)是默认模板，可以改写，也可以换数据。
- [报告模板](report-template.md)供学生填写或改写。
- [工作计划](WORKPLAN.md)对应课程目标、课堂阶段与评价。
- [实验设计](experiment-design.md)说明数据、对照条件和输出。
- [教师参考](teacher-reference.md)供课堂追问和评阅使用。

## 数据

默认 WDBC，复用第 11 讲随仓库提供的 `../11-over-fitting/data/wdbc.csv`。备选 Golub 白血病表达谱 `../06-multiple-testing/data/leukemia.csv`（72 × 7129）。学生也可以用自己找的数据。

## 运行

在本讲目录打开终端，建议使用独立 Python 环境。

```powershell
python -m pip install -r requirements.txt
python scripts/run_experiments.py --experiment E1
python scripts/run_experiments.py
```

指定 `E1`、`E2` 或 `E3` 可单独运行。课程脚本 `scripts/run_experiments.py` 里的数据路径仍沿用旧目录名，若报找不到 wdbc.csv，改用包装脚本 `python src/run_l12.py --experiment all`，它在运行时改正路径，输出在仓库根目录 `.tmp/lesson12/default/`。默认输出在仓库根目录 `.tmp/lesson12/default/`，运行无需联网。

课件由 `scripts/build_slides.py` 生成（另需 python-pptx 和 matplotlib），图片中间文件写到 `.tmp/lesson12/slide-figures/`。
