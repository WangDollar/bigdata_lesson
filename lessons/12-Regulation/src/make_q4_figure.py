"""第 12 讲 Q4 一页验证方案流程图（120 位患者 × 5,000 特征 × 含重复采样）。"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib import font_manager

COURSE_DIR = Path(__file__).resolve().parents[1]
OUT_DIR = COURSE_DIR / "outputs" / "figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

CANDIDATES = [
    "Noto Sans CJK SC", "Source Han Sans SC", "PingFang SC",
    "Heiti SC", "STHeiti", "Arial Unicode MS", "SimHei"
]
have = {f.name for f in font_manager.fontManager.ttflist}
plt.rcParams["font.sans-serif"] = [f for f in CANDIDATES if f in have] + ["DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["savefig.facecolor"] = "white"


def draw_q4():
    fig, ax = plt.subplots(figsize=(11.5, 7.4), dpi=200)
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 8.0)
    ax.axis("off")

    def box(x, y, w, h, text, fc="#f7f9fc", ec="#1f77b4", lw=1.4, fontsize=11):
        rect = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.1",
                                      facecolor=fc, edgecolor=ec, linewidth=lw)
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
                fontsize=fontsize, color="#222222", linespacing=1.4)

    def arrow(x1, y1, x2, y2, color="#444444", label=None, lx=0, ly=0):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="->", color=color, lw=1.6))
        if label:
            ax.text(lx, ly, label, fontsize=10, color=color, ha="center", va="center")

    ax.text(6.0, 7.75, "Q4 验证方案：120 位患者 × 5,000 特征，部分重复采样",
            ha="center", fontsize=14, fontweight="bold", color="#111111")

    box(0.3, 6.35, 11.4, 1.0,
        "阶段 0　划分单位 = 患者（同一患者的多次采样永不跨折）\n"
        "评价时 1 位患者只算 1 次（n = 120）；不再单独切 24 人测试集（E3）",
        fc="#eef4fa", ec="#1f77b4", fontsize=11.5)

    bg = patches.FancyBboxPatch((0.3, 1.45), 7.35, 4.55, boxstyle="round,pad=0.1",
                                facecolor="#fafafa", edgecolor="#888888", linestyle="--", linewidth=1.1)
    ax.add_patch(bg)
    ax.text(3.98, 5.72, "阶段 1　内部评价：按患者分组的嵌套 CV（5 × 4，E2）",
            ha="center", fontsize=11.5, fontweight="bold", color="#333333")

    box(0.55, 3.55, 3.3, 1.75,
        "外层训练折（约 96 人）\n内层 4 折选惩罚与 C\n填补、标准化、筛选\n都只在内层训练折 fit",
        fc="#fff8ee", ec="#d95f02")
    box(4.15, 3.55, 3.2, 1.75,
        "冻结模型与阈值\n阈值事前规定，\n或只用内层预测确定\n（不看外层留出折）",
        fc="#eef9ee", ec="#2ca02c")
    box(0.55, 1.7, 3.3, 1.5,
        "外层留出折（约 24 人）\n全程封存\n只用来打分",
        fc="#fdf2f2", ec="#c43c35", lw=1.5)
    box(4.15, 1.7, 3.2, 1.5,
        "汇总 120 人的预测\nAUC、折间 SD\n混淆矩阵、校准、区间",
        fc="#fdf2f2", ec="#c43c35", lw=1.5)

    box(8.0, 3.7, 3.7, 2.3,
        "阶段 2　锁定\n用全部 120 人重训一个模型\n冻结预处理、C、系数、阈值",
        fc="#eef9ee", ec="#2ca02c", lw=1.5)
    box(8.0, 1.45, 3.7, 1.95,
        "阶段 3　外部验证\n外院或前瞻新队列，零调参\n报 AUC、Sens/Spec（含分母）\n校准图、Brier、95% 区间",
        fc="#f3eef9", ec="#6b4c9a", lw=1.6)

    box(0.3, 0.2, 11.4, 0.85,
        "阶段 1 只是去偏后的内部证据，不等于跨院泛化；完成阶段 3 才能说明能否推广。",
        fc="#fffdf2", ec="#b58900", lw=1.3, fontsize=11.5)

    arrow(3.88, 4.42, 4.1, 4.42)
    arrow(5.75, 3.5, 5.75, 3.27, color="#2ca02c")
    arrow(3.9, 2.45, 4.1, 2.45, color="#c43c35")
    arrow(9.85, 3.65, 9.85, 3.45, color="#2ca02c")
    arrow(7.4, 4.85, 7.95, 4.85, color="#444444")

    fig.tight_layout()
    fig.savefig(OUT_DIR / "Q4-validation-scheme.png", dpi=200, bbox_inches="tight")
    plt.close(fig)
    print("Saved", OUT_DIR / "Q4-validation-scheme.png")


if __name__ == "__main__":
    draw_q4()
