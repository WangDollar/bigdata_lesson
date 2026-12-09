"""第 12 讲 E1–E3 统一风格作图脚本（读取 .tmp/lesson12/default/，输出至 .tmp/lesson12/figures/）。"""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib import font_manager
import numpy as np

COURSE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = COURSE_DIR.parents[1]
DATA_DIR = REPO_ROOT / ".tmp" / "lesson12" / "default"
OUT_DIR = REPO_ROOT / ".tmp" / "lesson12" / "figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 统一字体与白底风格
CANDIDATES = [
    "Noto Sans CJK SC", "Source Han Sans SC", "PingFang SC",
    "Heiti SC", "STHeiti", "Arial Unicode MS", "SimHei"
]
have = {f.name for f in font_manager.fontManager.ttflist}
chosen_fonts = [f for f in CANDIDATES if f in have] + ["DejaVu Sans"]
plt.rcParams["font.sans-serif"] = chosen_fonts
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["savefig.facecolor"] = "white"
plt.rcParams["axes.edgecolor"] = "#444444"
plt.rcParams["axes.linewidth"] = 0.8

# 全讲统一配色
COLORS = {
    "L2": "#1f77b4",                   # 蓝色：L2 / 默认基准
    "L1": "#d95f02",                   # 橙色：L1
    "Elastic Net": "#2ca02c",          # 绿色：Elastic Net
    "Nearly unregularized": "#7f7f7f", # 灰色：近似无惩罚
    "L2 C=0.01": "#9467bd",            # 紫色：过强惩罚 L2 C=0.01
    "nested": "#c43c35",               # 深红：嵌套 CV 外层
}


def read_csv(name):
    with (DATA_DIR / name).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def plot_e1_path():
    rows = read_csv("E1-path.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2), dpi=200)

    for model, marker in [("L1", "o"), ("L2", "s")]:
        sub = [r for r in rows if r["model"] == model]
        cs = [float(r["C"]) for r in sub]
        nz = [int(r["nonzero"]) for r in sub]
        val_auc = [float(r["validation_auc"]) for r in sub]
        tr_auc = [float(r["train_auc"]) for r in sub]

        axes[0].plot(cs, nz, marker=marker, lw=2, color=COLORS[model], label=model)
        axes[1].plot(cs, val_auc, marker=marker, lw=2, color=COLORS[model], label=f"{model} 验证 AUC")
        axes[1].plot(cs, tr_auc, ls="--", lw=1.2, alpha=0.65, color=COLORS[model], label=f"{model} 训练 AUC")

    # 左图：非零系数数
    axes[0].set_xscale("log")
    axes[0].set_xlabel("正则化参数 C（对数坐标，C 越小惩罚越强）")
    axes[0].set_ylabel("非零系数个数（共 30 特征）")
    axes[0].set_title("A. 非零系数个数随 C 的变化", fontsize=11)
    axes[0].set_ylim(-2, 33)
    axes[0].grid(True, ls=":", alpha=0.5)
    axes[0].legend(frameon=False, loc="center right")
    axes[0].annotate("C≤0.003：L1 全清零", xy=(0.003, 0.3), xytext=(0.002, 9.5),
                     arrowprops=dict(arrowstyle="->", color=COLORS["L1"], lw=1),
                     fontsize=8.5, color=COLORS["L1"])
    axes[0].annotate("L2 始终保留 30 个特征", xy=(0.1, 30), xytext=(0.02, 24.5),
                     arrowprops=dict(arrowstyle="->", color=COLORS["L2"], lw=1),
                     fontsize=8.5, color=COLORS["L2"])

    # 右图：AUC
    axes[1].set_xscale("log")
    axes[1].set_xlabel("正则化参数 C（对数坐标，C 越小惩罚越强）")
    axes[1].set_ylabel("ROC AUC")
    axes[1].set_title("B. 训练与验证 AUC 随 C 的变化", fontsize=11)
    axes[1].axhline(0.5, color="#888888", ls="--", lw=1)
    axes[1].text(0.18, 0.518, "随机猜测 (0.5)", fontsize=8.5, color="#666666")
    axes[1].set_ylim(0.47, 1.02)
    axes[1].grid(True, ls=":", alpha=0.5)
    axes[1].legend(frameon=False, loc="center right", bbox_to_anchor=(0.99, 0.36), fontsize=8.5)
    axes[1].annotate("L1 欠拟合 (0.500)", xy=(0.003, 0.5), xytext=(0.008, 0.62),
                     arrowprops=dict(arrowstyle="->", color=COLORS["L1"], lw=1),
                     fontsize=8.5, color=COLORS["L1"])
    axes[1].annotate("L1 峰值 C=3 (0.9967)", xy=(3.0, 0.9967), xytext=(0.15, 0.87),
                     arrowprops=dict(arrowstyle="->", color=COLORS["L1"], lw=1),
                     fontsize=8.5, color=COLORS["L1"])

    fig.tight_layout()
    fig.savefig(OUT_DIR / "E1-regularization-path.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_e2_cv():
    grid_rows = read_csv("E2-cv-grid.csv")
    nest_rows = read_csv("E2-nested-folds.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2), dpi=200, gridspec_kw={"width_ratios": [1.35, 1]})

    # 左图：普通 5 折 CV 网格曲线（均值 ± SD）
    offsets = {"L1": 0.92, "L2": 1.0, "Elastic Net": 1.08}
    for model, marker in [("L1", "o"), ("L2", "s"), ("Elastic Net", "^")]:
        sub = sorted([r for r in grid_rows if r["model"] == model], key=lambda x: float(x["C"]))
        cs = [float(r["C"]) * offsets[model] for r in sub]
        means = [float(r["mean_auc"]) for r in sub]
        sds = [float(r["sd_auc"]) for r in sub]
        axes[0].errorbar(cs, means, yerr=sds, marker=marker, lw=1.8, capsize=3,
                         color=COLORS[model], label=model)

    axes[0].set_xscale("log")
    axes[0].set_xticks([0.01, 0.1, 1.0, 10.0])
    axes[0].get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
    axes[0].set_xlabel("正则化参数 C（对数坐标，小幅错位防误差棒重叠）")
    axes[0].set_ylabel("5 折 CV ROC AUC（均值 ± SD）")
    axes[0].set_title("A. 开发集普通 5 折 CV 网格曲线（455 例）", fontsize=11)
    axes[0].set_ylim(0.955, 1.005)
    axes[0].grid(True, ls=":", alpha=0.5)
    axes[0].legend(frameon=False, loc="lower right")
    axes[0].annotate("选中 L2, C=1.0\n0.9958 ± 0.0052", xy=(1.0, 0.9958), xytext=(0.12, 0.970),
                     arrowprops=dict(arrowstyle="->", color=COLORS["L2"], lw=1.1),
                     fontsize=8.5, color=COLORS["L2"],
                     bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=COLORS["L2"], alpha=0.9))

    # 右图：普通 5 折择优均值 vs 嵌套 CV 外层 5 折
    folds = [int(r["fold"]) for r in nest_rows]
    outer_aucs = [float(r["outer_auc"]) for r in nest_rows]
    inner_aucs = [float(r["inner_best_auc"]) for r in nest_rows]
    labels = [f"{r['model']}\nC={r['C']}" for r in nest_rows]
    outer_mean = np.mean(outer_aucs)
    outer_sd = np.std(outer_aucs, ddof=1)
    best_cv = 0.9957688338493291

    axes[1].plot(folds, inner_aucs, marker="o", ls="--", lw=1.2, color="#888888", label="内层最优 AUC")
    axes[1].plot(folds, outer_aucs, marker="D", lw=2, color=COLORS["nested"], label="外层留出折 AUC")
    axes[1].axhline(best_cv, color=COLORS["L2"], ls="-.", lw=1.4, label=f"普通 5 折择优 ({best_cv:.4f})")
    axes[1].axhline(outer_mean, color=COLORS["nested"], ls=":", lw=1.4, label=f"嵌套外层均值 ({outer_mean:.4f})")

    for f_i, y_o, lbl in zip(folds, outer_aucs, labels):
        dy = -0.0042 if f_i in (3, 4) else 0.0022
        axes[1].text(f_i, y_o + dy, lbl, ha="center", va="center", fontsize=7.5, color="#333333")

    axes[1].set_xticks(folds)
    axes[1].set_xticklabels([f"折 {f}" for f in folds])
    axes[1].set_xlabel("外层折（每折 364 训练 / 91 评价）")
    axes[1].set_ylabel("ROC AUC")
    axes[1].set_title(f"B. 嵌套 CV 外层 5 折（均值 {outer_mean:.4f} ± {outer_sd:.4f}）", fontsize=11)
    axes[1].set_xlim(0.5, 5.5)
    axes[1].set_ylim(0.975, 1.003)
    axes[1].grid(True, ls=":", alpha=0.5)
    axes[1].legend(frameon=False, loc="lower left", fontsize=8)

    fig.tight_layout()
    fig.savefig(OUT_DIR / "E2-cv-and-nested.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_e2_flow():
    fig, ax = plt.subplots(figsize=(9.5, 4.6), dpi=200)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 5.2)
    ax.axis("off")

    def box(x, y, w, h, text, fc="#f7f9fc", ec="#1f77b4", lw=1.4, fontsize=9, bold=False):
        rect = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.12",
                                      facecolor=fc, edgecolor=ec, linewidth=lw)
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
                fontsize=fontsize, fontweight="bold" if bold else "normal", color="#222222")

    def arrow(x1, y1, x2, y2, color="#444444", label=None, lx=0, ly=0):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="->", color=color, lw=1.4))
        if label:
            ax.text(lx, ly, label, fontsize=8, color=color, ha="center")

    ax.text(5.0, 4.92, "嵌套交叉验证：单个外层折的数据流与防泄露边界", ha="center", fontsize=12, fontweight="bold")

    box(0.3, 2.0, 1.65, 1.2, "开发集\n455 例\n(分层 5 折)", fc="#eef4fa", ec="#1f77b4", bold=True)

    # 上支路：外层训练折
    box(2.55, 3.25, 2.15, 1.05, "外层训练折 X[fit]\n364 例（4/5）\n内层分层 4 折 CV", fc="#f7f9fc", ec="#1f77b4")
    box(5.25, 3.25, 2.15, 1.05, "每折内拟合 Pipeline\nStandardScaler.fit\n+ 逻辑回归（12 候选）", fc="#fff8ee", ec="#d95f02")
    box(7.85, 3.25, 1.85, 1.05, "选出最优超参数\n在全部 364 例上\nRefit 标准化 + 模型", fc="#eef9ee", ec="#2ca02c")

    # 下支路：外层留出折
    box(2.55, 0.65, 4.85, 1.05, "外层留出折 X[assess]（91 例，1/5）\n【全程封存】不参与标准化 fit、不参与惩罚类型与 C 的挑选", fc="#fdf2f2", ec="#c43c35", lw=1.6)
    box(7.85, 0.65, 1.85, 1.05, "仅做 transform\n与 predict_proba\n计算 outer_auc", fc="#fdf2f2", ec="#c43c35", bold=True)

    arrow(2.05, 2.9, 2.50, 3.75)
    arrow(2.05, 2.3, 2.50, 1.25)
    arrow(4.78, 3.78, 5.20, 3.78)
    arrow(7.48, 3.78, 7.80, 3.78)
    arrow(8.78, 3.15, 8.78, 1.80, color="#2ca02c", label="冻结参数", lx=9.35, ly=2.48)
    arrow(7.48, 1.18, 7.80, 1.18, color="#c43c35")

    ax.text(5.0, 0.15, "重复 5 个外层折 → 汇总 5 个 outer_auc 的均值与样本标准差，评价“标准化 + 调参 + 重训”整套流程",
            ha="center", fontsize=8.5, color="#555555")

    fig.tight_layout()
    fig.savefig(OUT_DIR / "E2-outer-fold-flow.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_e3_calibration():
    rows = read_csv("E3-calibration.csv")
    models = [
        ("Nearly unregularized", "近似无惩罚 (C=1e6)", COLORS["Nearly unregularized"]),
        ("L2 C=1", "L2 适度惩罚 (C=1)", COLORS["L2"]),
        ("L2 C=0.01", "L2 过强惩罚 (C=0.01)", COLORS["L2 C=0.01"]),
    ]

    fig, axes = plt.subplots(1, 3, figsize=(11.5, 4.0), dpi=200, sharey=True)
    for ax, (key, title, color) in zip(axes, models):
        sub = [r for r in rows if r["model"] == key]
        auc = float(sub[0]["auc"])
        brier = float(sub[0]["brier"])

        xs, ys, ns = [], [], []
        for r in sub:
            if r["mean_probability"] != "":
                xs.append(float(r["mean_probability"]))
                ys.append(float(r["observed_fraction"]))
                ns.append(int(r["n"]))

        ax.plot([0, 1], [0, 1], ls="--", color="#888888", lw=1.2, label="理想校准")
        ax.plot(xs, ys, marker="o", lw=2, ms=6.5, color=color, label="5 折 OOF 分箱")

        for x, y, n in zip(xs, ys, ns):
            dx, dy = 0.04, 0.05
            if key == "Nearly unregularized":
                if x < 0.1:
                    dx, dy = 0.02, 0.08
                elif x < 0.5:
                    dx, dy = 0.04, 0.04
                else:
                    dx, dy = -0.23, -0.02
            elif key == "L2 C=1":
                if x < 0.1:
                    dx, dy = 0.05, -0.01
                elif x < 0.4:
                    dx, dy = 0.05, -0.03
                elif x < 0.6:
                    dx, dy = -0.02, 0.07
                elif x < 0.8:
                    dx, dy = 0.04, -0.08
                else:
                    dx, dy = -0.24, -0.02
            elif key == "L2 C=0.01":
                if x < 0.2:
                    dx, dy = 0.05, -0.01
                elif x < 0.4:
                    dx, dy = 0.05, -0.03
                elif x < 0.6:
                    dx, dy = -0.18, 0.02
                elif x < 0.8:
                    dx, dy = -0.18, -0.05
                else:
                    dx, dy = -0.12, -0.11
            ax.text(x + dx, y + dy, f"n={n}", fontsize=8.5, color="#222222")

        ax.set_title(f"{title}\nAUC={auc:.4f} | Brier={brier:.4f}", fontsize=10)
        ax.set_xlabel("区间平均预测概率")
        ax.set_xlim(-0.04, 1.05)
        ax.set_ylim(-0.04, 1.06)
        ax.grid(True, ls=":", alpha=0.5)

    axes[0].set_ylabel("区间观察恶性发生率")
    axes[0].legend(frameon=False, loc="upper left", fontsize=8.5)
    fig.suptitle("开发集 455 例五折 OOF 校准对比（5 个等宽概率区间）", fontsize=11.5, y=1.02)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "E3-calibration.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    plot_e1_path()
    plot_e2_cv()
    plot_e2_flow()
    plot_e3_calibration()
    print("Generated 4 figures in", OUT_DIR)
