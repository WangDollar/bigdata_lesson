"""Q4 补充实验图：左，随机标签下筛选放在 CV 之外/之内；右，100 次 96/24 划分的 24 人测试 AUC。"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

C = Path(__file__).resolve().parents[1]
R, F = C / "outputs" / "results", C / "outputs" / "figures"
plt.rcParams["font.sans-serif"] = ["PingFang SC", "Heiti SC", "Arial Unicode MS", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

a = pd.read_csv(R / "supplementary-q4-screening.csv").set_index("labels")
h = pd.read_csv(R / "supplementary-q4-holdout24.csv")
fig, ax = plt.subplots(1, 2, figsize=(10.5, 4.2), dpi=200)

vals = [a.loc["随机标签", "outside_cv_auc"], a.loc["随机标签", "inside_cv_auc"]]
b = ax[0].bar(["筛选在 CV 之外\n（用了全部 120 人）", "筛选在 CV 之内\n（只用训练折）"], vals,
              color=["#c43c35", "#2ca02c"], width=0.55)
ax[0].axhline(0.5, color="#555", ls="--", lw=1)
ax[0].text(1.45, 0.51, "0.5 = 纯随机", ha="right", fontsize=9, color="#555")
for r, v in zip(b, vals):
    ax[0].text(r.get_x() + r.get_width() / 2, v + 0.015, f"{v:.3f}", ha="center", fontsize=11)
ax[0].set_ylim(0, 1)
ax[0].set_ylabel("AUC（5 折交叉验证）")
ax[0].set_title("标签被打乱后，筛选位置决定 AUC（20 次打乱的均值）", fontsize=10.5)

ax[1].hist(h["auc"], bins=12, color="#1f77b4", edgecolor="white")
ax[1].axvline(h["auc"].mean(), color="#c43c35", lw=1.5)
ax[1].text(h["auc"].mean() - 0.004, ax[1].get_ylim()[1] * 0.92, f"均值 {h['auc'].mean():.3f}", ha="right", color="#c43c35", fontsize=10)
ax[1].set_xlabel("24 人测试集上的 AUC")
ax[1].set_ylabel("划分次数（共 100 次）")
ax[1].set_title(f"同一方案换 100 种 96/24 划分，AUC 范围 {h['auc'].min():.2f}–{h['auc'].max():.2f}", fontsize=10.5)
for x in ax:
    x.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(F / "S2-q4-evidence.png", bbox_inches="tight")
print("saved")
