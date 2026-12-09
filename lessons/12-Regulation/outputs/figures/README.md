# 第 12 讲图表说明

- `E1-regularization-path.png`：E1-B 正则化路径图（左：L1/L2 非零系数个数随 `C` 对数变化；右：训练与验证 AUC 随 `C` 变化，341 训练 / 114 验证）。
- `E2-cv-and-nested.png`：E2 调参与评价对比图（左：455 例开发集普通 5 折 CV 网格曲线均值 ± SD；右：同外层 5 折下嵌套 CV 外层得分、内层最优得分与普通 5 折择优均值对比）。
- `E2-outer-fold-flow.png`：E2 嵌套交叉验证单个外层折的数据流与防泄露边界示意图。
- `E3-calibration.png`：E3 开发集 455 例五折 OOF 校准对比图（近似无惩罚 `C=1e6`、L2 `C=1`、L2 `C=0.01`，标注各非空区间样本量 `n`、AUC 与 Brier）。
- `Q4-validation-scheme.png`：Q4 小样本高维（120 位患者 × 5,000 特征 × 含重复采样）一页验证方案流程图。
