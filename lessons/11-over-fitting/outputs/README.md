# 第 11 讲 实验结果

结果从 `.tmp/lesson11/` 复制而来（2026-12-02）。课程脚本 `scripts/run_experiments.py` 没有改动。

| 位置 | 内容 |
|---|---|
| `results/E*.csv` | 课程实验 E1–E7 的原始结果（seed 1111） |
| `results/ext-e4-k/` | 自改实验：E4 的 `K_SELECT` 取 1–1000，共 17 个值；`summary.csv` 是汇总 |
| `results/q8/` | Q8-A：嵌套交叉验证与错误流程的对比，以及打乱标签的阴性对照 |
| `results/supplementary-checks.json` | 报告中其余补充核对的数字（`src/supplementary_checks.py`） |
| `figures/` | E1–E7、自改实验（X1）和 Q8 的图；每张图的说明见 `figures/README.md` |
| `summary-table.md` | 7 个实验的总结表 |

生成这些结果的脚本在 `src/`：

- `make_figures.py`：E1–E7 的图
- `ext_e4_k_sweep.py`：自改实验
- `q8_nested_cv.py`：Q8
- `supplementary_checks.py`：报告中其余的补充核对

脚本的输出路径仍然是仓库根目录的 `.tmp/lesson11/`。重跑之后，需要再复制到这里。
