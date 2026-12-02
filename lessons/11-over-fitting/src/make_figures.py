"""第 11 讲 E1–E7 结果图（报告用）。

先运行课程脚本生成 .tmp/lesson11/*.csv，再在任意目录运行：
    python .tmp/lesson11/make_figures.py
图片写到 .tmp/lesson11/figures/。不修改课程目录中的任何文件。
"""
import sys
sys.dont_write_bytecode = True          # 不在课程 scripts/ 下生成 __pycache__
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split, GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

REPO = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
LESSON = REPO / 'lessons' / '11-over-fitting'
sys.path.insert(0, str(LESSON / 'scripts'))
import run_experiments as R            # noqa: E402  只读取函数和常量

RES = REPO / '.tmp' / 'lesson11'
FIG = RES / 'figures'
FIG.mkdir(parents=True, exist_ok=True)

# ---- 统一风格 ----
BLUE, ORANGE, AQUA = '#257de0', '#f47230', '#00b894'   # 诚实估计 / 偏乐观的分数 / 第三组
GRAY, INK, INK2, GRID = '#8c8c8c', '#191919', '#666666', '#e6e6e6'
plt.rcParams.update({
    'font.sans-serif': ['PingFang SC', 'Hiragino Sans GB', 'Heiti SC', 'Arial Unicode MS'],
    'font.family': 'sans-serif', 'axes.unicode_minus': False,
    'figure.facecolor': 'white', 'axes.facecolor': 'white', 'savefig.facecolor': 'white',
    'axes.edgecolor': '#bfbfbf', 'axes.labelcolor': INK, 'xtick.color': INK2, 'ytick.color': INK2,
    'axes.spines.top': False, 'axes.spines.right': False, 'axes.grid': True, 'axes.grid.axis': 'y',
    'grid.color': GRID, 'grid.linewidth': 0.8, 'axes.axisbelow': True,
    'font.size': 10.5, 'axes.titlesize': 11.5, 'axes.titleweight': 'bold', 'axes.titlelocation': 'left',
    'legend.frameon': False, 'lines.linewidth': 2, 'lines.markersize': 7,
})


def wrap(text, width_in, size=10.5):
    n = max(20, int(width_in * 72 / (size * 1.02)) - 4)
    lines, cur = [], ''
    for ch in text:
        cur += ch
        if len(cur) >= n:
            if cur[-1] in '（“(':                 # 开括号不留在行尾
                lines.append(cur[:-1]); cur = cur[-1]
            else:
                lines.append(cur); cur = ''
        elif cur and cur[0] in '，。；：）”、' and lines:   # 闭标点不放行首
            lines[-1] += cur[0]; cur = cur[1:]
    if cur:
        lines.append(cur)
    return lines


def finish(fig, name, title, caption):
    w, h = fig.get_size_inches()
    lines = wrap(caption, w)
    fig.tight_layout()
    sp = fig.subplotpars
    cap_h = (0.12 + 0.235 * len(lines)) / h
    fig.subplots_adjust(top=sp.top - 0.42 / h, bottom=sp.bottom + cap_h)
    fig.suptitle(title, x=0.015, y=1 - 0.12 / h, ha='left', va='top', fontsize=14, fontweight='bold', color=INK)
    fig.text(0.015, 0.06 / h, '\n'.join(lines), ha='left', va='bottom', fontsize=10.5, color=INK2, linespacing=1.5)
    fig.savefig(FIG / f'{name}.png', dpi=200)
    plt.close(fig)
    return name, title, caption


def ref_line(ax, y=0.5, text='真值 0.5（无信号）', **_):
    ax.axhline(y, color=GRAY, ls='--', lw=1.2, zorder=1, label=text)


def label(ax, x, y, s, **kw):
    kw.setdefault('fontsize', 9.5); kw.setdefault('color', INK)
    ax.text(x, y, s, **kw)


df_w = pd.read_csv(R.DATA / 'wdbc.csv')
FEAT = [c for c in df_w.columns if c not in ('sample_id', 'malignant', 'split')]
X_all, y_all = df_w[FEAT].to_numpy(), df_w['malignant'].to_numpy()
TR_ROWS = np.where(df_w['split'].eq('train'))[0]
captions = []

# ================= E1-A =================
e1 = pd.read_csv(RES / 'E1-complexity.csv')
depths = [1, 2, 3, 5, 10, None]
rep_val = {d: [] for d in depths}
for s in range(200):
    a, b = train_test_split(np.arange(len(y_all)), test_size=0.3, stratify=y_all, random_state=s)
    for d in depths:
        m = DecisionTreeClassifier(max_depth=d, random_state=R.SEED).fit(X_all[a], y_all[a])
        rep_val[d].append(roc_auc_score(y_all[b], m.predict_proba(X_all[b])[:, 1]))
rv_mean = np.array([np.mean(rep_val[d]) for d in depths]); rv_sd = np.array([np.std(rep_val[d], ddof=1) for d in depths])
x = np.arange(6); xt = ['1', '2', '3', '5', '10', '不限']
fig, ax = plt.subplots(figsize=(9, 5.4))
ax.fill_between(x, rv_mean - rv_sd, rv_mean + rv_sd, color=AQUA, alpha=0.15, lw=0)
ax.plot(x, e1.train_auc, 'o-', color=ORANGE, label='训练 AUC')
ax.plot(x, e1.validation_auc, 's-', color=BLUE, label='验证 AUC（课程给定划分）')
ax.plot(x, rv_mean, 'D--', color=AQUA, ms=6, label='验证 AUC（200 次随机划分均值 ±1 SD）')
for xv in [0.5, 2.5]:
    ax.axvline(xv, color='#bfbfbf', ls=':', lw=1.2)
for xc, t in [(0, '欠拟合'), (1.5, '合适'), (4, '过拟合')]:
    ax.text(xc, 1.012, t, ha='center', va='bottom', fontsize=11, color=INK, fontweight='bold')
ax.annotate('', xy=(5.18, e1.validation_auc.iloc[-1]), xytext=(5.18, e1.train_auc.iloc[-1]),
            arrowprops=dict(arrowstyle='<->', color=INK2, lw=1.2))
label(ax, 5.25, (e1.train_auc.iloc[-1] + e1.validation_auc.iloc[-1]) / 2, f'差距\n{e1.train_auc.iloc[-1]-e1.validation_auc.iloc[-1]:.3f}', va='center', color=INK2)
ax.annotate('', xy=(-0.16, e1.validation_auc.iloc[0]), xytext=(-0.16, e1.train_auc.iloc[0]),
            arrowprops=dict(arrowstyle='<->', color=INK2, lw=1.2))
label(ax, -0.22, (e1.train_auc.iloc[0] + e1.validation_auc.iloc[0]) / 2, f'差距\n{e1.train_auc.iloc[0]-e1.validation_auc.iloc[0]:.3f}', ha='right', va='center', color=INK2)
for i in [1, 5]:
    label(ax, x[i], e1.validation_auc.iloc[i] - 0.012, f'{e1.validation_auc.iloc[i]:.3f}', ha='center', va='top')
ax.set_xticks(x, xt); ax.set_xlabel('决策树最大深度（复杂度 →）'); ax.set_ylabel('AUC')
ax.set_xlim(-0.8, 5.75); ax.set_ylim(0.83, 1.03)
ax.legend(loc='lower center', ncol=3, fontsize=9.5, bbox_to_anchor=(0.5, -0.02))
captions.append(finish(fig, 'E1A-complexity', 'E1-A  复杂度曲线：决策树深度 1 → 不限（WDBC）',
    '树越深训练 AUC 越接近 1，验证 AUC 在深度 2 之后不再上升、两者差距持续扩大（过拟合），深度 1 两者都偏低（欠拟合）；'
    '200 次随机划分的均值显示课程划分上 0.927→0.892 的下降约一半是随机误差。'))

# ================= E1-B =================
e1b = pd.read_csv(RES / 'E1-sample-features.csv')
g = e1b.groupby(['n', 'noise_features']).agg(tr=('train_auc', 'mean'), va=('validation_auc', 'mean'), sd=('validation_auc', 'std')).reset_index()
fig, ax = plt.subplots(figsize=(9, 5.4))
n0, n3 = g[g.noise_features == 0], g[g.noise_features == R.N_NOISE]
ax.plot(n0.n, (n0.tr + n3.tr.values) / 2, 'o--', color=ORANGE, label='训练 AUC（两种条件均 ≈1.000）')
ax.errorbar(n0.n, n0.va, yerr=n0.sd, fmt='s-', color=BLUE, capsize=4, label='验证 AUC：原始 30 个特征')
ax.errorbar(n3.n, n3.va, yerr=n3.sd, fmt='D-', color=AQUA, capsize=4, label=f'验证 AUC：+{R.N_NOISE} 个纯噪声特征')
for (_, r0), (_, r3) in zip(n0.iterrows(), n3.iterrows()):
    label(ax, r0.n + 8, (r0.va + r3.va) / 2, f'差 {r0.va - r3.va:.3f}', va='center', color=INK2)
ax.set_xticks([40, 100, 200, 398]); ax.set_xlabel('训练样本量 n'); ax.set_ylabel('AUC（10 次重复均值，误差线 ±1 SD）')
ax.set_ylim(0.93, 1.008); ax.set_xlim(20, 440)
ax.legend(loc='lower right', fontsize=9.5)
captions.append(finish(fig, 'E1B-sample-noise', 'E1-B  学习曲线：样本量 × 无关特征（逻辑回归，WDBC）',
    f'加入 {R.N_NOISE} 个噪声特征后训练 AUC 仍≈1，只看训练分数分辨不出差别；验证 AUC 下降且样本越多下降越少（0.031→0.013），'
    '说明过拟合的严重程度取决于模型与数据的相对关系。'))

# ================= E2 =================
cv = pd.read_csv(RES / 'E2-cv.csv'); dele = pd.read_csv(RES / 'E2-case-deletion.csv')
base = dele.baseline_auc.iloc[0]
X_tr, X_val, y_tr, y_val = R.load_wdbc()
g69 = TR_ROWS[69]; diffs = []
for s in range(200):
    a, b = train_test_split(np.arange(len(y_all)), test_size=0.3, stratify=y_all, random_state=s)
    if g69 not in a:
        continue
    full = DecisionTreeClassifier(random_state=R.SEED).fit(X_all[a], y_all[a]); a2 = a[a != g69]
    drop = DecisionTreeClassifier(random_state=R.SEED).fit(X_all[a2], y_all[a2])
    diffs.append(roc_auc_score(y_all[b], drop.predict_proba(X_all[b])[:, 1]) - roc_auc_score(y_all[b], full.predict_proba(X_all[b])[:, 1]))
diffs = np.array(diffs)
fig, axs = plt.subplots(1, 3, figsize=(15, 5.2), gridspec_kw=dict(width_ratios=[1, 1.25, 1.1]))
ax = axs[0]; rng = np.random.default_rng(0)
for i, (mname, lab, col) in enumerate([('tree', '不限深度决策树', AQUA), ('logistic', '标准化+逻辑回归', BLUE)]):
    v = cv[cv.model == mname].auc.to_numpy()
    ax.scatter(i + rng.uniform(-0.12, 0.12, len(v)), v, s=36, color=col, alpha=0.8, edgecolor='white', lw=0.8, zorder=3)
    ax.hlines(v.mean(), i - 0.25, i + 0.25, color=INK, lw=2, zorder=4)
    label(ax, i, 0.872, f'均值 {v.mean():.3f}\nSD {v.std(ddof=1):.3f}', ha='center', va='top')
ax.set_xticks([0, 1], ['不限深度决策树', '标准化+逻辑回归']); ax.set_xlim(-0.5, 1.5); ax.set_ylim(0.83, 1.01)
ax.set_ylabel('AUC'); ax.set_title('A  同一批 25 个折的 AUC')
ax = axs[1]
k = (dele.mean_absolute_probability_change * len(y_val)).round().to_numpy()
jit = np.random.default_rng(1).uniform(-0.25, 0.25, len(k))
oth = dele.removed_train_index != 69
ax.scatter(k[oth] + jit[oth], dele.validation_auc[oth], s=22, color=BLUE, alpha=0.55, edgecolor='white', lw=0.5, label='删除其他单条训练记录', zorder=3)
r69 = dele[dele.removed_train_index == 69].iloc[0]
ax.scatter([round(r69.mean_absolute_probability_change * len(y_val))], [r69.validation_auc], s=80, color=ORANGE, edgecolor='white', lw=1.5, zorder=5, label='删除 W0099（影响最大）')
ax.axhline(base, color=GRAY, ls='--', lw=1.2)
label(ax, 6.6, base - 0.0012, f'基线（不删）{base:.3f}', ha='left', va='top', color=INK2, fontsize=9)
ch = dele[dele.mean_absolute_probability_change > 0]
label(ax, 0.3, 0.934, f'340 次删除：预测完全不变（堆在左下角）\n58 次改变预测，其中 {(ch.validation_auc > base + 1e-12).sum()} 次 AUC 变高', va='top', color=INK2, fontsize=9)
label(ax, r69.mean_absolute_probability_change * len(y_val) - 0.6, r69.validation_auc + 0.0015, f'W0099：{base:.3f}→{r69.validation_auc:.3f}', ha='right', fontsize=9)
ax.set_xlabel('被改判的验证样本数（共 171）'); ax.set_ylabel('删除后的验证 AUC'); ax.set_ylim(0.884, 0.937)
ax.set_xticks([0, 5, 10, 15, 20]); ax.set_title('B  每次删 1 条训练记录（课程划分）')
ax.legend(loc='upper left', bbox_to_anchor=(0, 0.86), fontsize=9)
ax = axs[2]
bins = np.arange(-0.06, 0.0625, 0.005)
ax.hist(diffs, bins=bins, color=BLUE, alpha=0.85, edgecolor='white')
ax.axvline(0, color=GRAY, ls='--', lw=1.2)
ax.axvline(r69.validation_auc - base, color=ORANGE, lw=2)
label(ax, r69.validation_auc - base + 0.002, ax.get_ylim()[1] * 0.9, f'课程划分\n+{r69.validation_auc-base:.3f}', fontsize=9)
label(ax, -0.058, ax.get_ylim()[1] * 0.9, f'{len(diffs)} 次其他划分\n平均 {diffs.mean():+.4f}\n变高 {np.mean(diffs>0):.0%} / 变低 {np.mean(diffs<0):.0%}', va='top', fontsize=9, color=INK2)
ax.set_xlabel('删除 W0099 后验证 AUC 的变化'); ax.set_ylabel('划分次数'); ax.set_title('C  换其他随机划分再删 W0099')
captions.append(finish(fig, 'E2-stability', 'E2  分数和预测稳定吗？折间波动与单条记录的影响（WDBC）',
    '不限深度决策树的折间波动约是逻辑回归的 8 倍；删掉影响最大的 W0099 只在课程这份验证集上让 AUC 变高，'
    '换其他划分后平均变化≈0，说明“删了分数更高”来自随机误差和高方差模型，而不是坏数据。'))

# ================= E3 =================
e3 = pd.read_csv(RES / 'E3-scaling.csv')
preds = {}
for scope in ['all_X_leaky', 'training_only']:
    sc = StandardScaler().fit(np.vstack([X_tr, X_val]) if scope == 'all_X_leaky' else X_tr)
    m = LogisticRegression(C=0.1, max_iter=2000).fit(sc.transform(X_tr), y_tr)
    preds[scope] = m.predict_proba(sc.transform(X_val))[:, 1]
rng = np.random.default_rng(2); boot = {k: [] for k in preds}; bd = []
for _ in range(2000):
    i = rng.integers(0, len(y_val), len(y_val))
    if len(set(y_val[i])) < 2:
        continue
    a1, a2 = (roc_auc_score(y_val[i], preds[k][i]) for k in ['all_X_leaky', 'training_only'])
    boot['all_X_leaky'].append(a1); boot['training_only'].append(a2); bd.append(a1 - a2)
fig, ax = plt.subplots(figsize=(9, 3.9))
rows = [('training_only', '只用训练 X 拟合 scaler（398 条）', BLUE), ('all_X_leaky', '用全部 X 拟合 scaler（569 条，泄露）', ORANGE)]
for yi, (k, lab, col) in enumerate(rows):
    lo, hi = np.percentile(boot[k], [2.5, 97.5]); v = e3.set_index('scaler_fit').auc[k]
    ax.hlines(yi, lo, hi, color=col, lw=3, alpha=0.45); ax.plot(v, yi, 'o', color=col, ms=10, zorder=3)
    label(ax, v, yi + 0.2, f'{v:.4f}', ha='center', va='bottom')
    label(ax, (lo + hi) / 2, yi - 0.13, f'95% 区间 {lo:.3f}–{hi:.3f}', ha='center', va='top', color=INK2, fontsize=9)
ax.set_yticks([0, 1], [r[1] for r in rows]); ax.set_ylim(-0.7, 1.75); ax.set_xlim(0.955, 1.005)
ax.grid(axis='x', color=GRID); ax.grid(axis='y', visible=False)
ax.set_xlabel('验证 AUC（线段 = 对 171 条验证集 bootstrap 的 95% 区间）')
lo, hi = np.percentile(bd, [2.5, 97.5])
label(ax, 0.956, 1.55, f'两者之差 {e3.auc.iloc[0]-e3.auc.iloc[1]:+.4f}（配对 bootstrap 95% 区间 {lo:+.4f}～{hi:+.4f}）', color=INK2, fontsize=9.5)
captions.append(finish(fig, 'E3-scaling', 'E3  标准化在哪些记录上 fit？（WDBC，逻辑回归 C=0.1）',
    '标准化器多看到 171 条验证集特征（不含标签）只让 AUC 变化 0.001，远小于验证 AUC 本身的随机误差：'
    '无监督泄露违反“只用训练部分 fit”的原则，但在同分布数据上影响很小。'))

# ================= E4 =================
e4 = pd.read_csv(RES / 'E4-feature-selection.csv')
per = e4.groupby(['method', 'repeat']).auc.mean().unstack(0)
from sklearn.model_selection import StratifiedKFold   # noqa: E402
dn = pd.read_csv(R.DATA / 'null-omics.csv'); Xn = dn.filter(like='gene_').to_numpy()
unsup = []
top = np.argsort(Xn.var(0))[-R.K_SELECT:]
for rep in range(20):
    y = np.random.default_rng(R.SEED + rep).permutation(dn.y.to_numpy()); Xs = Xn[:, top]; a_ = []
    for a, b in StratifiedKFold(5, shuffle=True, random_state=R.SEED + rep).split(Xn, y):
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(Xs[a], y[a])
        a_.append(roc_auc_score(y[b], m.predict_proba(Xs[b])[:, 1]))
    unsup.append(np.mean(a_))
fig, ax = plt.subplots(figsize=(9, 5.4))
groups = [(per.global_selection_leaky.to_numpy(), f'CV 前用全部标签\n筛 {R.K_SELECT} 个特征（泄露）', ORANGE),
          (per.fold_pipeline.to_numpy(), '每个训练折内筛选\n（Pipeline，正确）', BLUE),
          (np.array(unsup), 'CV 前按方差筛选\n（不看标签，对照）', AQUA)]
rng = np.random.default_rng(3); jx = rng.uniform(-0.1, 0.1, 20)
for i in range(20):
    ax.plot([0 + jx[i], 1 + jx[i]], [groups[0][0][i], groups[1][0][i]], color='#d9d9d9', lw=0.8, zorder=1)
for gi, (v, lab, col) in enumerate(groups):
    ax.scatter(gi + jx, v, s=40, color=col, edgecolor='white', lw=0.8, zorder=3)
    ax.hlines(v.mean(), gi - 0.28, gi + 0.28, color=INK, lw=2, zorder=4)
    label(ax, gi + 0.31, v.mean(), f'{v.mean():.3f}', va='center', fontweight='bold', bbox=dict(fc='white', ec='none', pad=1))
ax.set_xticks([0, 1, 2], [g_[1] for g_ in groups]); ax.set_xlim(-0.5, 2.6); ax.set_ylim(0.3, 1.0)
ax.set_ylabel(f'每轮五折平均 AUC（20 轮，每轮一组新随机标签）')
ref_line(ax); ax.legend(loc='upper right', fontsize=9.5)
label(ax, 0.5, 0.965, f'20/20 轮泄露做法都更高（灰线连接同一轮）', ha='center', color=INK2, fontsize=9.5)
captions.append(finish(fig, 'E4-feature-selection', f'E4  特征筛选放在哪里？（null-omics：180 条 × 1000 个纯噪声特征）',
    '在没有任何信号的数据上，先用全部标签筛特征让 20 轮全部虚高到约 0.84；折内筛选和不看标签的方差筛选都在 0.5 附近，'
    '虚高完全来自验证折标签的泄露。'))

# ================= E5 =================
e5 = pd.read_csv(RES / 'E5-patient-split.csv')
dp = pd.read_csv(R.DATA / 'repeated-patients.csv'); Xp = dp.filter(like='marker_').to_numpy(); yp = dp.y.to_numpy(); gp = dp.patient_id.to_numpy()
lr = {('row', 'tr'): [], ('row', 'va'): [], ('group', 'tr'): [], ('group', 'va'): []}
for rep in range(10):
    sp = {'row': train_test_split(np.arange(len(dp)), test_size=0.3, stratify=yp, random_state=R.SEED + rep),
          'group': next(GroupShuffleSplit(1, test_size=0.3, random_state=R.SEED + rep).split(Xp, yp, gp))}
    for k_, (a, b) in sp.items():
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=5000)).fit(Xp[a], yp[a])
        lr[(k_, 'tr')].append(roc_auc_score(yp[a], m.predict_proba(Xp[a])[:, 1]))
        lr[(k_, 'va')].append(roc_auc_score(yp[b], m.predict_proba(Xp[b])[:, 1]))
fig, axs = plt.subplots(1, 2, figsize=(13, 5.3), gridspec_kw=dict(width_ratios=[1, 1.1]))
ax = axs[0]; rng = np.random.default_rng(4)
for i, (meth, lab, col) in enumerate([('row_split_leaky', '按行随机划分\n（泄露）', ORANGE), ('group_split', '按患者分组划分\n（正确）', BLUE)]):
    s_ = e5[e5.method == meth]; v = s_.auc.to_numpy()
    ax.scatter(i + rng.uniform(-0.1, 0.1, len(v)), v, s=44, color=col, edgecolor='white', lw=0.8, zorder=3)
    ax.hlines(v.mean(), i - 0.25, i + 0.25, color=INK, lw=2, zorder=4)
    label(ax, i + 0.28, v.mean(), f'{v.mean():.3f}', va='center', fontweight='bold')
    label(ax, i, 1.04, f'两边共有患者 {s_.overlap_patients.mean():.1f} 人', ha='center', color=INK2, fontsize=9)
ax.set_xticks([0, 1], ['按行随机划分\n（泄露）', '按患者分组划分\n（正确）']); ax.set_xlim(-0.5, 1.6); ax.set_ylim(0.25, 1.09)
ax.set_ylabel('验证 AUC（10 次重复）'); ax.set_title('A  1-近邻：认出熟人 vs 预测新患者'); ref_line(ax)
ax.legend(loc='center right', fontsize=9.5)
ax = axs[1]
for i, (k_, lab) in enumerate([('row', '按行随机划分（泄露）'), ('group', '按患者分组划分（正确）')]):
    t, v = np.mean(lr[(k_, 'tr')]), np.mean(lr[(k_, 'va')])
    ax.plot([i, i], [v, t], color='#bfbfbf', lw=3, zorder=1)
    ax.plot(i, t, 'o', color=ORANGE, ms=11, zorder=3, label='训练 AUC' if i == 0 else None)
    ax.plot(i, v, 's', color=BLUE, ms=11, zorder=3, label='验证 AUC' if i == 0 else None)
    label(ax, i + 0.08, t, f'{t:.3f}', va='center'); label(ax, i + 0.08, v, f'{v:.3f}', va='center')
    label(ax, i - 0.08, (t + v) / 2, f'差距\n{t - v:.3f}', ha='right', va='center', color=INK2, fontsize=9)
ax.set_xticks([0, 1], ['按行随机划分（泄露）', '按患者分组划分（正确）']); ax.set_xlim(-0.6, 1.6); ax.set_ylim(0.25, 1.09)
ax.set_ylabel('AUC（10 次重复均值）'); ax.set_title('B  逻辑回归：泄露把过拟合藏了起来'); ref_line(ax)
ax.legend(loc='lower right', fontsize=9.5)
captions.append(finish(fig, 'E5-patient-split', 'E5  按行划分 vs 按患者划分（100 位模拟患者 × 4 条几乎相同的记录）',
    '按行划分让同一患者同时出现在训练和验证两边，1-近邻靠“认人”得到 0.987，按患者划分回到 0.5 附近；'
    '泄露还会掩盖过拟合：逻辑回归按患者划分时训练与验证相差 0.45，按行划分时看起来只差 0.08。'))

# ================= E6 =================
e6 = pd.read_csv(RES / 'E6-repeated-selection.csv')
s6 = e6.groupby('candidates').agg(h=('reused_holdout_auc', 'mean'), f=('fresh_audit_auc', 'mean'),
                                 h10=('reused_holdout_auc', lambda v: v.quantile(.1)), h90=('reused_holdout_auc', lambda v: v.quantile(.9)),
                                 f10=('fresh_audit_auc', lambda v: v.quantile(.1)), f90=('fresh_audit_auc', lambda v: v.quantile(.9))).reset_index()
sd0 = np.sqrt((40 + 40 + 1) / (12 * 40 * 40)); rng = np.random.default_rng(0)
theory = [0.5 + sd0 * rng.standard_normal((20000, k_)).max(1).mean() for k_ in s6.candidates]
fig, ax = plt.subplots(figsize=(9, 5.4))
ax.fill_between(s6.candidates, s6.h10, s6.h90, color=ORANGE, alpha=0.13, lw=0)
ax.fill_between(s6.candidates, s6.f10, s6.f90, color=BLUE, alpha=0.13, lw=0)
ax.plot(s6.candidates, s6.h, 'o-', color=ORANGE, label='被选中者在“用来挑选的留出集”上的 AUC（80 条）')
ax.plot(s6.candidates, s6.f, 's-', color=BLUE, label='同一个被选中者在新数据上的 AUC（400 条）')
ax.plot(s6.candidates, theory, 'x', color=INK, ms=8, mew=1.6, label='理论值：0.5 + 0.065 × E[k 个正态数的最大值]')
ax.set_xscale('log'); ax.set_xticks(s6.candidates, [str(c) for c in s6.candidates]); ax.minorticks_off()
ax.set_xlim(0.8, 260); ax.set_ylim(0.4, 0.82)
ref_line(ax)
last = s6.iloc[-1]
ax.annotate('', xy=(215, last.f), xytext=(215, last.h), arrowprops=dict(arrowstyle='<->', color=INK2, lw=1.2))
label(ax, 165, (last.h + last.f) / 2, f'偏差\n+{last.h - last.f:.3f}', ha='right', va='center', color=INK2)
for _, r_ in s6[s6.candidates > 1].iterrows():
    label(ax, r_.candidates, r_.h + 0.012, f'{r_.h:.3f}', ha='center', va='bottom', fontsize=9)
ax.set_xlabel('从多少个候选里挑留出集 AUC 最高者（对数刻度）'); ax.set_ylabel('AUC（100 次模拟均值，阴影 = 10–90% 分位）')
ax.legend(loc='upper left', fontsize=9.2)
captions.append(finish(fig, 'E6-repeated-selection', 'E6  反复用同一份留出集挑最高分（200 个毫无预测能力的候选）',
    '候选越多，被选中者在用来挑选的留出集上分数越高，而在新数据上始终是 0.5：挑最高分把随机误差变成了系统性的乐观偏差，'
    '偏差大小与理论预测一致。'))

# ================= E7 =================
rng7 = np.random.default_rng(R.SEED)
def cohort(n, flip=False):
    y = rng7.integers(0, 2, n); d = y + rng7.normal(0, 1.2, n); s = (1 - y if flip else y) + rng7.normal(0, 0.2, n)
    return np.column_stack([d, s]), y
Xt7, yt7 = cohort(400); Xi7, yi7 = cohort(200); Xn7, yn7 = cohort(200, flip=True)
e7 = pd.read_csv(RES / 'E7-domain-shift.csv').set_index(['model', 'cohort']).auc
fig, axs = plt.subplots(1, 2, figsize=(13, 5.3))
ax = axs[0]; xs = [0, 1, 2]
for name, cols, lab, col, mk in [('both_markers', [0, 1], '两个指标（含中心代理）', ORANGE, 'o'), ('biological_only', [0], '只用疾病指标', BLUE, 's')]:
    m = make_pipeline(StandardScaler(), LogisticRegression()).fit(Xt7[:, cols], yt7)
    vals = [roc_auc_score(yt7, m.predict_proba(Xt7[:, cols])[:, 1]), e7[(name, 'internal')], e7[(name, 'shifted_simulated_site')]]
    ax.plot(xs, vals, marker=mk, color=col, label=lab)
    for xv, v in zip(xs, vals):
        label(ax, xv + 0.07, v + (0.03 if name == 'both_markers' else -0.05), f'{v:.4f}' if v < 0.01 or v > 0.99 else f'{v:.3f}', fontsize=9)
ax.set_xticks(xs, ['训练', '内部验证', '模拟新中心']); ax.set_xlim(-0.3, 2.6); ax.set_ylim(-0.08, 1.12)
ax.set_ylabel('AUC'); ax.set_title('A  模型：训练≈内部（没有过拟合），外部崩溃'); ref_line(ax, text='0.5 = 随机排序')
label(ax, 1.05, 0.1, 'AUC < 0.5：排序颠倒\n（比随机更差）', color=INK2, fontsize=9)
ax.legend(loc='center left', bbox_to_anchor=(0, 0.33), fontsize=9.5)
ax = axs[1]
for j, lab, col, mk in [(1, '中心代理指标', ORANGE, 'o'), (0, '疾病指标', BLUE, 's')]:
    vals = [roc_auc_score(yi7, Xi7[:, j]), roc_auc_score(yn7, Xn7[:, j])]
    ax.plot([0, 1], vals, marker=mk, color=col, label=lab)
    for xv, v in zip([0, 1], vals):
        label(ax, xv + (0.06 if xv else -0.06), v, f'{v:.3f}', ha='left' if xv else 'right', va='center')
ax.set_xticks([0, 1], ['原中心（内部验证）', '模拟新中心']); ax.set_xlim(-0.45, 1.5); ax.set_ylim(-0.08, 1.12)
ax.set_ylabel('单个特征直接排序的 AUC'); ax.set_title('B  诊断：哪个特征与标签的关系变了'); ref_line(ax, text='0.5 = 随机排序')
ax.legend(loc='lower left', fontsize=9.5)
captions.append(finish(fig, 'E7-domain-shift', 'E7  换个中心就掉分，一定是过拟合吗？（模拟数据）',
    '两个指标模型训练和内部验证都≈1（没有过拟合），到新中心 AUC≈0，原因是它依赖的中心代理指标与标签的关系在新中心反转；'
    '外部掉分可能来自分布变化，而不一定是过拟合。'))

# ---- 图注清单 ----
md = ['# 第 11 讲 E1–E7 结果图', '', '由 `.tmp/lesson11/make_figures.py` 生成。', '']
for name, title, cap in captions:
    md += [f'## {title}', '', f'![{title}]({name}.png)', '', cap, '']
(FIG / 'README.md').write_text('\n'.join(md), encoding='utf-8')
print('\n'.join(f'{n}.png' for n, _, _ in captions))
