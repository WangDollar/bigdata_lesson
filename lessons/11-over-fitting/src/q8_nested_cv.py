"""Q8-A 实现：嵌套交叉验证（按患者分组、折内增强、患者级评分），与 E5 式错误流程对比。

数据：课程 data/repeated-patients.csv（100 位患者 × 4 条记录，标签按患者随机 → 真值 AUC = 0.5）。
所以本实验同时是阴性对照：正确流程应在 0.5 附近，有泄露的流程会明显偏高。

运行：python .tmp/lesson11/q8/q8_nested_cv.py            # 已有结果时只重画图
      python .tmp/lesson11/q8/q8_nested_cv.py --rerun    # 重新计算
输出：.tmp/lesson11/q8/q8-outer-folds.csv；图在 .tmp/lesson11/figures/Q8-*.png
不读写课程目录以外的输入，不修改课程目录。
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path
import time

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

REPO = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
DATA = REPO / 'lessons' / '11-over-fitting' / 'data' / 'repeated-patients.csv'
OUT = REPO / '.tmp' / 'lesson11' / 'q8'
FIG = REPO / '.tmp' / 'lesson11' / 'figures'
OUT.mkdir(parents=True, exist_ok=True); FIG.mkdir(parents=True, exist_ok=True)

# ---- 事先定好的设置 ----
SEED = 1111
N_REPEATS, N_OUTER, N_INNER = 10, 5, 5
N_COPIES, NOISE = 2, 0.1          # 每条样本增强 2 个副本；噪声 SD = 0.1 × 训练部分的特征 SD
K_SELECT = 20                     # 40 个 marker 中筛 20 个
# 候选按“从简单到复杂”排列，一倍标准误规则在并列时选靠前的
CANDIDATES = [
    ('LR C=0.01', lambda: LogisticRegression(C=0.01, max_iter=5000)),
    ('LR C=0.1', lambda: LogisticRegression(C=0.1, max_iter=5000)),
    ('LR C=1', lambda: LogisticRegression(C=1, max_iter=5000)),
    ('RF depth=2', lambda: RandomForestClassifier(n_estimators=100, max_depth=2, random_state=SEED, n_jobs=-1)),
    ('RF depth=4', lambda: RandomForestClassifier(n_estimators=100, max_depth=4, random_state=SEED, n_jobs=-1)),
    ('RF depth=8', lambda: RandomForestClassifier(n_estimators=100, max_depth=8, random_state=SEED, n_jobs=-1)),
]
CONDITIONS = {   # split: 划分单位；aug_in_fit: 是否只在每次 fit 的训练部分增强；pre_aug: 是否先对全部数据增强
    'correct':        dict(split='group', aug_in_fit=True,  pre_aug=False),
    'row_split':      dict(split='row',   aug_in_fit=True,  pre_aug=False),
    'aug_then_row':   dict(split='row',   aug_in_fit=False, pre_aug=True),
    'aug_then_group': dict(split='group', aug_in_fit=False, pre_aug=True),
}


def add_noise_copies(X, rng, sd):
    return np.vstack([X] + [X + rng.normal(size=X.shape) * sd * NOISE for _ in range(N_COPIES)])


def fit(cand_idx, X, y, aug, seed):
    if aug:                                   # 增强只用这次 fit 的训练部分，噪声大小也只按训练部分的 SD
        rng = np.random.default_rng(seed)
        X = add_noise_copies(X, rng, X.std(0)); y = np.tile(y, N_COPIES + 1)
    model = make_pipeline(StandardScaler(), SelectKBest(f_classif, k=K_SELECT), CANDIDATES[cand_idx][1]())
    return model.fit(X, y)


def patient_auc(y, p, g):
    """患者级 AUC：同一患者的所有预测取平均，每人一个分数。"""
    d = pd.DataFrame(dict(y=y, p=p, g=g)).groupby('g').agg(y=('y', 'first'), p=('p', 'mean'))
    return roc_auc_score(d.y, d.p)


def splits(kind, n, X, y, g, seed):
    if kind == 'group':
        return StratifiedGroupKFold(n, shuffle=True, random_state=seed).split(X, y, g)
    return StratifiedKFold(n, shuffle=True, random_state=seed).split(X, y)


def run_condition(name, cfg, X0, y0, g0, n_repeats=N_REPEATS, verbose=True):
    rows = []
    for rep in range(n_repeats):
        X, y, g = X0, y0, g0
        if cfg['pre_aug']:                    # 错误/对照：先对全部 400 条增强（SD 也用全部数据）
            rng = np.random.default_rng(SEED + 7 * rep)
            X = add_noise_copies(X0, rng, X0.std(0)); y = np.tile(y0, N_COPIES + 1); g = np.tile(g0, N_COPIES + 1)
        for fold, (a, b) in enumerate(splits(cfg['split'], N_OUTER, X, y, g, SEED + rep)):
            Xa, ya, ga = X[a], y[a], g[a]
            scores = np.zeros((len(CANDIDATES), N_INNER))
            for j, (ia, ib) in enumerate(splits(cfg['split'], N_INNER, Xa, ya, ga, SEED + 100 + rep)):
                for c in range(len(CANDIDATES)):
                    m = fit(c, Xa[ia], ya[ia], cfg['aug_in_fit'], SEED + 1000 * rep + 10 * fold + j)
                    scores[c, j] = patient_auc(ya[ib], m.predict_proba(Xa[ib])[:, 1], ga[ib])
            mean, se = scores.mean(1), scores.std(1, ddof=1) / np.sqrt(N_INNER)
            best = int(mean.argmax())
            chosen = int(np.flatnonzero(mean >= mean[best] - se[best])[0])   # 一倍标准误规则
            m = fit(chosen, Xa, ya, cfg['aug_in_fit'], SEED + 1000 * rep + 10 * fold + 9)
            rows.append(dict(condition=name, repeat=rep, fold=fold, chosen=CANDIDATES[chosen][0],
                             inner_cv_auc_of_chosen=mean[chosen], inner_cv_auc_best=mean[best],
                             outer_patient_auc=patient_auc(y[b], m.predict_proba(X[b])[:, 1], g[b]),
                             test_patients=len(set(g[b])), overlap_patients=len(set(ga) & set(g[b]))))
        if verbose:
            print(f'  {name} repeat {rep} done', flush=True)
    return rows


if '--rerun' in sys.argv or not (OUT / 'q8-outer-folds.csv').exists():
    df = pd.read_csv(DATA)
    X0, y0, g0 = df.filter(like='marker_').to_numpy(), df['y'].to_numpy(), df['patient_id'].to_numpy()
    allrows = []
    for name, cfg in CONDITIONS.items():
        t = time.time(); allrows += run_condition(name, cfg, X0, y0, g0)
        print(f'{name}: {time.time() - t:.0f}s', flush=True)
    pd.DataFrame(allrows).to_csv(OUT / 'q8-outer-folds.csv', index=False)

R = pd.read_csv(OUT / 'q8-outer-folds.csv')

# ---- 阴性对照：打乱患者级标签 N_PERM 次，每次完整跑一遍正确流程（1 次 5 折外层） ----
N_PERM = 30
PERM_FILE = OUT / 'q8-permutation.csv'
if '--rerun' in sys.argv or not PERM_FILE.exists():
    df = pd.read_csv(DATA)
    X0, y0, g0 = df.filter(like='marker_').to_numpy(), df['y'].to_numpy(), df['patient_id'].to_numpy()
    pat = pd.Series(y0, index=g0).groupby(level=0).first()
    prow = []
    for k in range(N_PERM):
        lab = dict(zip(pat.index, np.random.default_rng(SEED + 5000 + k).permutation(pat.to_numpy())))
        yp = np.array([lab[x] for x in g0])
        for r_ in run_condition('correct', CONDITIONS['correct'], X0, yp, g0, n_repeats=1, verbose=False):
            prow.append(dict(r_, permutation=k))
        print(f'  permutation {k} done', flush=True)
    pd.DataFrame(prow).to_csv(PERM_FILE, index=False)
P = pd.read_csv(PERM_FILE)
perm_means = P.groupby('permutation').outer_patient_auc.mean()
print(f'permutation control: mean of {N_PERM} label sets {perm_means.mean():.3f} (sd {perm_means.std(ddof=1):.3f}, '
      f'range {perm_means.min():.3f}-{perm_means.max():.3f}); share above 0.5: {(perm_means > 0.5).mean():.0%}')
summ = R.groupby('condition').agg(outer_mean=('outer_patient_auc', 'mean'), outer_sd=('outer_patient_auc', 'std'),
                                  outer_min=('outer_patient_auc', 'min'), outer_max=('outer_patient_auc', 'max'),
                                  inner_chosen=('inner_cv_auc_of_chosen', 'mean'), overlap=('overlap_patients', 'mean'),
                                  test_patients=('test_patients', 'mean')).reindex(list(CONDITIONS))
rep_means = R.groupby(['condition', 'repeat']).outer_patient_auc.mean().unstack(0)[list(CONDITIONS)]
summ['repeat_mean_min'] = rep_means.min(); summ['repeat_mean_max'] = rep_means.max()
summ.to_csv(OUT / 'q8-summary.csv')
chosen = pd.crosstab(R.chosen, R.condition).reindex(index=[c[0] for c in CANDIDATES], columns=list(CONDITIONS)).fillna(0).astype(int)
chosen.to_csv(OUT / 'q8-chosen-candidates.csv')
pd.set_option('display.width', 220)
print(summ.round(3).to_string()); print(chosen.to_string())

# ================= 图 =================
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

BLUE, ORANGE, AQUA = '#257de0', '#f47230', '#00b894'
GRAY, INK, INK2, GRID = '#8c8c8c', '#191919', '#666666', '#e6e6e6'
plt.rcParams.update({
    'font.sans-serif': ['PingFang SC', 'Hiragino Sans GB', 'Heiti SC', 'Arial Unicode MS'], 'font.family': 'sans-serif',
    'axes.unicode_minus': False, 'figure.facecolor': 'white', 'axes.facecolor': 'white', 'savefig.facecolor': 'white',
    'axes.edgecolor': '#bfbfbf', 'axes.labelcolor': INK, 'xtick.color': INK2, 'ytick.color': INK2,
    'axes.spines.top': False, 'axes.spines.right': False, 'axes.grid': True, 'axes.grid.axis': 'y',
    'grid.color': GRID, 'grid.linewidth': 0.8, 'axes.axisbelow': True, 'font.size': 10.5,
    'legend.frameon': False, 'lines.linewidth': 2, 'lines.markersize': 7})


def wrap(text, n):
    lines, cur = [], ''
    for ch in text:
        cur += ch
        if len(cur) >= n:
            lines.append(cur); cur = ''
        elif cur and cur[0] in '，。；：）、' and lines:
            lines[-1] += cur[0]; cur = cur[1:]
    return [x.strip() for x in lines + ([cur] if cur else [])]


def finish(fig, path, title, cap, top_extra=0.42, chars=None):
    w, h = fig.get_size_inches()
    lines = wrap(cap, chars or int(w * 72 / 10.7) - 4)
    fig.tight_layout(); sp = fig.subplotpars
    fig.subplots_adjust(top=sp.top - top_extra / h, bottom=sp.bottom + (0.12 + 0.235 * len(lines)) / h)
    fig.suptitle(title, x=0.012, y=1 - 0.12 / h, ha='left', va='top', fontsize=14, fontweight='bold', color=INK)
    fig.text(0.012, 0.06 / h, '\n'.join(lines), ha='left', va='bottom', fontsize=10.5, color=INK2, linespacing=1.5)
    fig.savefig(path, dpi=200); plt.close(fig)


# ---- 对比图 ----
LABELS = {'correct': '正确：嵌套 CV\n按患者分折、折内增强', 'row_split': '错误：按行划分\n（折内增强）',
          'aug_then_row': '错误：先增强\n再按行划分', 'aug_then_group': '对照：先增强\n再按患者划分'}
COLORS = {'correct': BLUE, 'row_split': ORANGE, 'aug_then_row': ORANGE, 'aug_then_group': AQUA}
fig, axs = plt.subplots(1, 3, figsize=(17.5, 6.2), gridspec_kw=dict(width_ratios=[1.55, 1, 0.62]))
ax = axs[0]; rng = np.random.default_rng(5)
for i, c in enumerate(CONDITIONS):
    v = R[R.condition == c].outer_patient_auc.to_numpy(); s = summ.loc[c]
    ax.scatter(i + rng.uniform(-0.16, 0.16, len(v)), v, s=22, color=COLORS[c], alpha=0.65, edgecolor='white', lw=0.5, zorder=3)
    ax.hlines(s.outer_mean, i - 0.3, i + 0.3, color=INK, lw=2.2, zorder=4)
    ax.annotate(f'{s.outer_mean:.3f}', (i + 0.31, s.outer_mean), va='center', fontsize=10, fontweight='bold', color=INK,
                xytext=(2, 0), textcoords='offset points', bbox=dict(fc='white', ec='none', pad=1))
    ax.plot(i, s.inner_chosen, 'D', mfc='white', mec=INK, mew=1.5, ms=8, zorder=5,
            label='内层被选中候选的 CV 分数（均值）' if i == 0 else None)
    ax.text(i, 1.075, f'测试折与训练共有患者\n平均 {s.overlap:.1f} / {s.test_patients:.0f} 人', ha='center', va='bottom', fontsize=8.8, color=INK2)
ax.axhline(0.5, color=GRAY, ls='--', lw=1.2, label='真值 0.5（标签随机）')
ax.set_xticks(range(4), [LABELS[c] for c in CONDITIONS]); ax.set_xlim(-0.55, 3.75); ax.set_ylim(0.0, 1.2)
ax.set_yticks(np.arange(0, 1.01, 0.2))
ax.set_ylabel('外层测试折的患者级 AUC（5 折 × 10 次重复 = 50 个点）')
ax.set_title('A  外层评价：只有不让同一患者跨集合的流程回到 0.5', loc='left', fontsize=11.5, fontweight='bold')
ax.legend(loc='lower left', fontsize=9.5)
ax = axs[1]; ax.grid(False)
M = chosen.to_numpy()
ax.imshow(M, cmap=matplotlib.colors.LinearSegmentedColormap.from_list('b', ['#ffffff', '#cce3fd', '#519ced', '#1757ac']),
          vmin=0, vmax=50, aspect='auto')
for (r_, c_), v in np.ndenumerate(M):
    ax.text(c_, r_, str(v), ha='center', va='center', fontsize=10.5, color='white' if v > 30 else INK)
ax.set_xticks(range(4), [LABELS[c].replace('\n', '\n') for c in CONDITIONS], fontsize=9)
ax.set_yticks(range(len(CANDIDATES)), [c[0] for c in CANDIDATES])
for sp_ in ax.spines.values():
    sp_.set_visible(False)
ax.set_xticks(np.arange(-0.5, 4, 1), minor=True); ax.set_yticks(np.arange(-0.5, len(CANDIDATES), 1), minor=True)
ax.grid(which='minor', color='white', lw=2); ax.tick_params(which='minor', length=0)
ax.set_title('B  内层选中了哪个候选（50 次外层中的次数）', loc='left', fontsize=11.5, fontweight='bold')
ax = axs[2]; rng = np.random.default_rng(6)
ax.scatter(rng.uniform(-0.16, 0.16, len(perm_means)), perm_means, s=30, color=BLUE, alpha=0.75, edgecolor='white', lw=0.6, zorder=3,
           label=f'每组新随机标签（{N_PERM} 组，5 折均值）')
ax.hlines(perm_means.mean(), -0.3, 0.3, color=INK, lw=2.2, zorder=4)
ax.annotate(f'{perm_means.mean():.3f}', (0.31, perm_means.mean()), va='center', fontsize=10, fontweight='bold', color=INK,
            xytext=(2, 0), textcoords='offset points', bbox=dict(fc='white', ec='none', pad=1))
ax.plot(0.5, summ.loc['correct', 'outer_mean'], 'D', mfc='white', mec=BLUE, mew=1.8, ms=9, zorder=5,
        label=f'课程给定的那组标签（{summ.loc["correct", "outer_mean"]:.3f}）')
ax.axhline(0.5, color=GRAY, ls='--', lw=1.2)
ax.set_xlim(-0.5, 0.9); ax.set_xticks([0], ['正确流程\n打乱患者级标签']); ax.set_ylim(0.0, 1.2); ax.set_yticks(np.arange(0, 1.01, 0.2))
ax.set_title('C  阴性对照：换新随机标签', loc='left', fontsize=11.5, fontweight='bold')
ax.legend(loc='lower left', fontsize=8.8)
sc, sr, sa, sg = (summ.loc[c] for c in CONDITIONS)
cap = (f'在标签随机（真值 0.5）的数据上，按行划分让同一患者出现在两边，外层 AUC 达到 {sr.outer_mean:.3f}（先增强再按行划分同样 {sa.outer_mean:.3f}），'
       f'内层几乎总是挑最会“记住”样本的深随机森林；按患者划分的流程为 {sc.outer_mean:.3f}（先增强但按患者划分 {sg.outer_mean:.3f}），'
       f'略高于 0.5 来自这一组固定标签的偶然性：换 {N_PERM} 组新随机标签后平均为 {perm_means.mean():.3f}。')
finish(fig, FIG / 'Q8-compare.png', 'Q8-A  正确流程 vs E5 式错误流程（repeated-patients：100 人 × 4 条，标签随机）', cap,
       top_extra=0.75)

# ---- 流程图 ----
fig, ax = plt.subplots(figsize=(13, 9.2)); ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.axis('off')


def box(x, y, w, h, text, fc='white', ec='#bfbfbf', lw=1.2, ls='-', fs=10, weight='normal', color=INK, align='center'):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.4,rounding_size=1.2', fc=fc, ec=ec, lw=lw, ls=ls))
    tx = x + w / 2 if align == 'center' else x + 1.2
    ax.text(tx, y + h / 2, text, ha=align, va='center', fontsize=fs, fontweight=weight, color=color, linespacing=1.45)


def arrow(x1, y1, x2, y2, text=None, tx=None, ty=None, color='#7a7a7a'):
    ax.annotate('', xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle='-|>', color=color, lw=1.4, mutation_scale=14))
    if text:
        ax.text(tx if tx is not None else (x1 + x2) / 2 + 1, ty if ty is not None else (y1 + y2) / 2, text,
                fontsize=9, color=INK2, va='center')


TRAIN_FC, TRAIN_EC, LOCK_FC, LOCK_EC = '#eef5fd', BLUE, '#f5f5f5', '#7a7a7a'
box(28, 92, 44, 5.5, '100 名患者 × 4 次采样（每人一个诊断）', fs=11, weight='bold')
arrow(50, 92, 50, 87.5)
box(20, 80, 60, 6.5, '外层：StratifiedGroupKFold  5 折 × 10 次重复\n按患者分组、按诊断分层（外层只负责评价）', fs=10)
arrow(40, 80, 33, 74.5, '约 80 人', 23.5, 77.5)
arrow(66, 80, 80, 74.5, '约 20 人', 81, 78.5)
# 外层训练容器
ax.add_patch(FancyBboxPatch((2, 18), 60, 56, boxstyle='round,pad=0.4,rounding_size=1.5', fc='#fafcff', ec=TRAIN_EC, lw=1.4))
ax.text(4, 71.5, '外层训练患者（约 80 人 × 4 条）', fontsize=11, fontweight='bold', color=INK, va='center')
ax.text(4, 67.8, '内层：按患者分组的 5 折 CV（只在外层训练患者内部进行）', fontsize=9.5, color=INK2, va='center')
box(4, 48, 27.5, 16.5, '内层训练折\n① 每条加噪声得到 2 个副本\n   噪声大小只按训练部分的 SD\n   副本沿用原患者编号\n② Pipeline 只在这里 fit：\n   标准化 → 筛 20 个特征 → 模型',
    fc=TRAIN_FC, ec=TRAIN_EC, fs=9.3, align='left')
box(34, 48, 26, 16.5, '内层验证折（不增强）\n\n每人 4 条预测取平均\n→ 每人 1 个分数\n→ 患者级 AUC', fs=9.5)
arrow(31.9, 56, 33.6, 56)
box(4, 33, 56, 11, '6 个事先定好的候选，每个都跑完内层 5 折：\nL2 逻辑回归 C = 0.01 / 0.1 / 1      随机森林 max_depth = 2 / 4 / 8\n按“一倍标准误”规则选定（分数相近时选更简单的）', fs=9.5)
arrow(32, 47.6, 32, 44.4)
box(4, 21, 56, 8.5, '用全部外层训练患者重训选中的配置（同样折内增强 + Pipeline）', fc=TRAIN_FC, ec=TRAIN_EC, fs=9.8)
arrow(32, 32.6, 32, 29.9)
# 外层测试
box(67, 52, 30, 21.5, '外层测试患者（约 20 人 × 4 条）\n\n锁定：不增强\n不参与任何拟合和挑选\n每次外层只用一次', fc=LOCK_FC, ec=LOCK_EC, ls='--', fs=9.8)
box(67, 21, 30, 13, '在外层测试患者上预测\n每人 4 条取平均\n→ 患者级 AUC（记 1 个分数）', fs=9.8)
arrow(60.4, 25.2, 66.6, 25.2)
arrow(82, 51.6, 82, 34.4)
arrow(82, 20.6, 70, 12.5)
box(18, 4, 64, 8, '汇总 50 个外层患者级 AUC：均值 ± SD\n＝“整套建模流程”的内部估计（不代表外部验证）', fs=10, weight='bold')
arrow(32, 20.6, 40, 12.5)
ax.text(84, 8, '最终模型：用全部 100 人\n重跑内层选择后重训\n（本身没有独立分数）', fontsize=9, color=INK2, va='center')
ax.text(1, 8, '阴性对照：打乱患者级\n标签后整套流程应≈0.5', fontsize=9, color=INK2, va='center')
finish(fig, FIG / 'Q8-flowchart.png', 'Q8-A  定稿流程：100 名患者 × 4 次采样的嵌套交叉验证',
       '挑选只发生在内层、评价只发生在外层；同一患者的所有样本及其增强副本始终在同一边，所有需要 fit 的步骤只用训练部分，'
       '评分按患者汇总，外层测试折从不参与挑选。', top_extra=0.3)
print('figures saved')
