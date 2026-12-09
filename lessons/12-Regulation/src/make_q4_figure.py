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
    fig, ax = plt.subplots(figsize=(11.5, 6.8), dpi=200)
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 7.6)
    ax.axis("off")

    def box(x, y, w, h, text, fc="#f7f9fc", ec="#1f77b4", lw=1.4, fontsize=8.8, bold=False, ha="center"):
        rect = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.12",
                                      facecolor=fc, edgecolor=ec, linewidth=lw)
        ax.add_patch(rect)
        tx = x + w / 2 if ha == "center" else x + 0.18
        ax.text(tx, y + h / 2, text, ha=ha, va="center",
                fontsize=fontsize, fontweight="bold" if bold else "normal", color="#222222", linespacing=1.35)

    def arrow(x1, y1, x2, y2, color="#444444", label=None, lx=0, ly=0):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="->", color=color, lw=1.4))
        if label:
            ax.text(lx, ly, label, fontsize=8, color=color, ha="center", va="center")

    # 标题
    ax.text(6.0, 7.32, "Q4 小样本高维验证方案（120 位患者 × 5,000 特征 × 含重复采样）",
            ha="center", fontsize=12.5, fontweight="bold", color="#111111")

    # 阶段 0：数据与单位定义
    box(0.3, 6.05, 11.4, 0.92,
        "【阶段 0 · 人群与单位界定】120 位目标人群患者（5,000 维，部分重复采样）  |  划分单位 = patient_id（同患者永不跨折）\n"
        "建模去偏权重：优先取首诊/基线采样，或患者内汇总 / 赋权 1/k_i  |  评价硬约束：严格 1 位患者计 1 次（n=120）  |  不硬切 24 人测试集（阳性仅 7–10 例，证据依据 E3）",
        fc="#eef4fa", ec="#1f77b4", lw=1.5, fontsize=8.5, bold=False)

    # 左半区：内部流程评价（重复分组分层嵌套 CV）
    outer_bg = patches.FancyBboxPatch((0.3, 1.55), 7.35, 4.15, boxstyle="round,pad=0.12",
                                      facecolor="#fafafa", edgecolor="#888888", linestyle="--", linewidth=1.1)
    ax.add_patch(outer_bg)
    ax.text(3.98, 5.52, "【阶段 1 · 内部流程评价】全部 120 人 → 重复按患者分组分层嵌套 CV（外层 5 折 × 内层 4 折，证据依据 E2）",
            ha="center", fontsize=8.8, fontweight="bold", color="#333333")

    box(0.55, 3.85, 3.25, 1.35,
        "外层训练折 X[fit]（约 96 位患者）\n内层 4 折 StratifiedGroupKFold：\n仅在内层训练折 fit 完整 Pipeline：\n填补 → 标准化 → 折内筛选 → 正则化\n（Elastic Net / L2 网格，证据依据 E1）",
        fc="#fff8ee", ec="#d95f02", fontsize=8.2)

    box(4.25, 3.85, 3.15, 1.35,
        "内层选出最优超参数 & 冻结阈值\n① 在全部 X[fit] 上 Refit 完整 Pipeline\n② 阈值按临床事前规定，或仅在\nX[fit] 内层 OOF 上按代价选定并冻结\n（严禁看外层留出折调阈值）",
        fc="#eef9ee", ec="#2ca02c", fontsize=8.2)

    box(0.55, 1.85, 3.10, 1.35,
        "外层留出折 X[assess]（约 24 位患者）\n【全程封存】\n不参与填补、标准化、筛选、\n超参数选择与阈值设定",
        fc="#fdf2f2", ec="#c43c35", lw=1.5, fontsize=8.3)

    box(4.35, 1.85, 3.05, 1.35,
        "一次性外层评价（患者级，1 人 1 预测）\n汇总 5 折外层 OOF（共 120 人）输出：\n• AUC 与外层折间 SD（流程波动）\n• 含分母混淆矩阵、校准图与 Brier\n• 患者级 Bootstrap 95% 区间",
        fc="#fdf2f2", ec="#c43c35", lw=1.5, fontsize=8.2, bold=False)

    # 右半区：最终定型与外部验证
    box(8.15, 3.85, 3.55, 1.85,
        "【阶段 2 · 全量开发定型与锁定】\n用全部 120 位患者按相同内层 4 折\n规则选参并重训唯一最终模型，\n同时冻结：\n① 填补/标准化/特征筛选规则\n② 正则化超参数与模型系数\n③ 决策阈值（与必要时重校准）",
        fc="#eef9ee", ec="#2ca02c", lw=1.5, fontsize=8.3)

    box(8.15, 1.55, 3.55, 1.85,
        "【阶段 3 · 独立外部验证】\n来源：独立外院（多中心）或\n前瞻性新入组患者队列（零调参）\n全套报告（患者级）：\n• 区分度（AUC）\n• 锁定阈值下 Sens/Spec（含分母）\n• 校准图（每箱 n）与 Brier（依据 E3）\n• 患者级 Bootstrap 95% 区间",
        fc="#f3eef9", ec="#6b4c9a", lw=1.6, fontsize=8.3)

    # 底部证据声明条
    box(0.3, 0.25, 11.4, 0.92,
        "【证据范围声明】阶段 1 的嵌套 CV 仅提供“去偏后的内部建模流程证据”，因样本量仅 120 人无独立内部测试集，不能等同于跨院泛化；\n"
        "唯有完成阶段 3 独立外部验证且区分度、阈值错判、校准与不确定性均达临床可接受标准后，才具备进一步临床应用基础。",
        fc="#fffdf2", ec="#b58900", lw=1.3, fontsize=8.4)

    # 箭头
    arrow(3.98, 5.93, 3.98, 5.76)
    arrow(9.92, 5.93, 9.92, 5.76)
    arrow(3.85, 4.52, 4.20, 4.52)
    arrow(5.82, 3.80, 5.82, 3.25, color="#2ca02c", label="冻结模型+阈值", lx=6.58, ly=3.53)
    arrow(3.70, 2.52, 4.28, 2.52, color="#c43c35", label="仅预测", lx=3.99, ly=2.72)
    arrow(9.92, 3.80, 9.92, 3.45, color="#2ca02c", label="锁定版本", lx=10.55, ly=3.62)

    fig.tight_layout()
    fig.savefig(OUT_DIR / "Q4-validation-scheme.png", dpi=200, bbox_inches="tight")
    plt.close(fig)
    print("Saved", OUT_DIR / "Q4-validation-scheme.png")


if __name__ == "__main__":
    draw_q4()
