"""自改实验：E4 改变特征筛选数 K_SELECT，其他条件不变。

只修改 run_experiments.K_SELECT 后调用原来的 e4()，保证除 k 以外与课程实验完全一致。
运行：python .tmp/lesson11/ext_e4_k_sweep.py
输出：.tmp/lesson11/ext-e4-k/（每个 k 的原始 CSV 与汇总）、.tmp/lesson11/figures/X1-E4-k-sweep.png
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

REPO = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(REPO / 'lessons' / '11-over-fitting' / 'scripts'))
import run_experiments as R            # noqa: E402

KS = [1, 2, 5, 10, 20, 50, 100, 144, 200, 300, 500, 700, 800, 900, 950, 990, 1000]
OUT = REPO / '.tmp' / 'lesson11' / 'ext-e4-k'
FIG = REPO / '.tmp' / 'lesson11' / 'figures'
OUT.mkdir(parents=True, exist_ok=True); FIG.mkdir(parents=True, exist_ok=True)

rows = []
RERUN = '--rerun' in sys.argv or not (OUT / 'summary.csv').exists()
for k in (KS if RERUN else []):
    R.K_SELECT = k
    d = OUT / f'k{k:04d}'; d.mkdir(exist_ok=True)
    R.e4(d)
    df = pd.read_csv(d / 'E4-feature-selection.csv')
    per = df.groupby(['method', 'repeat']).auc.mean().unstack(0)
    for m in ['global_selection_leaky', 'fold_pipeline']:
        v = per[m]
        rows.append(dict(k=k, method=m, mean=v.mean(), sd_rounds=v.std(ddof=1), min_round=v.min(), max_round=v.max(),
                         leaky_gt_fold=int((per.global_selection_leaky > per.fold_pipeline).sum()),
                         identical=bool(np.allclose(per.global_selection_leaky, per.fold_pipeline))))
    print(f'k={k:5d}  leaky {per.global_selection_leaky.mean():.3f}  fold {per.fold_pipeline.mean():.3f}', flush=True)
if RERUN:
    S = pd.DataFrame(rows); S.to_csv(OUT / 'summary.csv', index=False)
else:
    S = pd.read_csv(OUT / 'summary.csv')
R.K_SELECT = 20

# ---- 图（与 make_figures.py 同一风格） ----
BLUE, ORANGE, GRAY, INK, INK2, GRID = '#257de0', '#f47230', '#8c8c8c', '#191919', '#666666', '#e6e6e6'
plt.rcParams.update({
    'font.sans-serif': ['PingFang SC', 'Hiragino Sans GB', 'Heiti SC', 'Arial Unicode MS'], 'font.family': 'sans-serif',
    'axes.unicode_minus': False, 'figure.facecolor': 'white', 'axes.facecolor': 'white', 'savefig.facecolor': 'white',
    'axes.edgecolor': '#bfbfbf', 'axes.labelcolor': INK, 'xtick.color': INK2, 'ytick.color': INK2,
    'axes.spines.top': False, 'axes.spines.right': False, 'axes.grid': True, 'axes.grid.axis': 'y',
    'grid.color': GRID, 'grid.linewidth': 0.8, 'axes.axisbelow': True, 'font.size': 10.5,
    'legend.frameon': False, 'lines.linewidth': 2, 'lines.markersize': 7})
L = S[S.method == 'global_selection_leaky'].set_index('k'); F = S[S.method == 'fold_pipeline'].set_index('k')


def wrap(text, n):
    lines, cur = [], ''
    for ch in text:
        cur += ch
        if len(cur) >= n:
            lines.append(cur); cur = ''
        elif cur and cur[0] in '，。；：）、' and lines:
            lines[-1] += cur[0]; cur = cur[1:]
    return [x.strip() for x in lines + ([cur] if cur else [])]


def lab(ax, k_, dy=9, txt=None):
    ax.annotate(txt or f'{L.loc[k_, "mean"]:.3f}', (k_, L.loc[k_, 'mean']), xytext=(0, dy), textcoords='offset points',
                ha='center', fontsize=9.5, color=INK, bbox=dict(fc='white', ec='none', pad=1))


fig, axs = plt.subplots(1, 2, figsize=(14, 5.8), gridspec_kw=dict(width_ratios=[1.45, 1]))
for ax, sub in [(axs[0], S.k.unique()), (axs[1], [k for k in S.k.unique() if k >= 500])]:
    l, f = L.loc[sub], F.loc[sub]
    ax.fill_between(l.index, l.min_round, l.max_round, color=ORANGE, alpha=0.13, lw=0)
    ax.fill_between(f.index, f.min_round, f.max_round, color=BLUE, alpha=0.13, lw=0)
    ax.plot(l.index, l['mean'], 'o-', color=ORANGE, label='CV 前用全部标签筛选（泄露）')
    ax.plot(f.index, f['mean'], 's-', color=BLUE, label='每个训练折内筛选（Pipeline，正确）')
    ax.axhline(0.5, color=GRAY, ls='--', lw=1.2, label='真值 0.5（无信号）')
    ax.set_ylim(0.3, 1.02)
ax = axs[0]
ax.axvline(144, color='#bfbfbf', ls=':', lw=1.2)
ax.text(150, 0.32, 'k = 144\n= 训练折样本数', color=INK2, fontsize=9, va='bottom')
ax.axvspan(500, 1250, color='#f3f3f3', zorder=0, lw=0)
ax.text(780, 0.995, '右图放大', ha='center', va='top', color=INK2, fontsize=9)
ax.set_xscale('log'); ticks = [1, 5, 20, 50, 200, 1000]
ax.set_xticks(ticks, [str(t) for t in ticks]); ax.minorticks_off(); ax.set_xlim(0.8, 1250)
for k_ in [1, 20, 200]:
    lab(ax, k_)
lab(ax, 300, txt=f'{L.loc[300, "mean"]:.3f}')
ax.set_xlabel('筛选保留的特征数 k（对数刻度）'); ax.set_ylabel('AUC（20 轮均值，阴影 = 20 轮的最小–最大）')
ax.set_title('A  k 从 1 到 1000：泄露做法先升后降', loc='left', fontsize=11.5, fontweight='bold')
ax.legend(loc='lower left', bbox_to_anchor=(0, 1.07), ncol=3, fontsize=9.5)
ax = axs[1]
for k_ in [500, 700, 800, 900, 950]:
    lab(ax, k_)
ax.annotate(f'990：{L.loc[990, "mean"]:.3f}\n1000：{L.loc[1000, "mean"]:.3f}（两种做法完全相同）', (995, 0.497),
            xytext=(1008, 0.97), textcoords='data', ha='right', va='top', multialignment='right', fontsize=9, color=INK,
            arrowprops=dict(arrowstyle='-', color=INK2, lw=0.8))
gt990 = int(F.loc[990, 'leaky_gt_fold'])
ax.text(510, 0.34, f'k = 990（只排除最不相关的 10 个）时虚高只剩 {L.loc[990, "mean"] - F.loc[990, "mean"]:+.3f}，\n'
        f'但 20 轮中仍有 {gt990} 轮泄露做法更高：偏差小，却依然是系统性的', fontsize=9, color=INK2)
ax.set_xlim(480, 1015); ax.set_xticks([500, 600, 700, 800, 900, 1000])
ax.set_xlabel('筛选保留的特征数 k（线性刻度，k ≥ 500）')
ax.set_title('B  放大 k = 500–1000：800、900 离 0.5 还很远', loc='left', fontsize=11.5, fontweight='bold')
title = '自改实验  E4 改变筛选特征数 k（null-omics 1000 个纯噪声特征，其他条件不变）'
cap = (f'错误做法的虚高随 k 增大而上升，在 k≈200–300 时最大（{L["mean"].max():.3f}），之后迅速下降，k=900 仍有 {L.loc[900, "mean"]:.3f}，'
       f'k=1000 时等于不筛选、与正确做法完全相同；正确做法不论 k 取多少都在 0.5 附近：虚高来自“用全部标签挑特征”这一步。')
fig.tight_layout(); sp = fig.subplotpars; h = fig.get_size_inches()[1]
lines = wrap(cap, 92)
fig.subplots_adjust(top=sp.top - 0.6 / h, bottom=sp.bottom + (0.12 + 0.235 * len(lines)) / h)
fig.suptitle(title, x=0.012, y=1 - 0.12 / h, ha='left', va='top', fontsize=14, fontweight='bold', color=INK)
fig.text(0.012, 0.06 / h, '\n'.join(lines), ha='left', va='bottom', fontsize=10.5, color=INK2, linespacing=1.5)
fig.savefig(FIG / 'X1-E4-k-sweep.png', dpi=200)
print(S.pivot(index='k', columns='method', values='mean').round(3).assign(
    leaky_gt=S[S.method == 'fold_pipeline'].set_index('k').leaky_gt_fold,
    leaky_range=L.min_round.round(2).astype(str) + '–' + L.max_round.round(2).astype(str)).to_string())
