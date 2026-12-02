"""第 11 讲报告中的补充核对（讨论中临时做过、原先没有存档的那些数字）。

运行（仓库根目录，conda 环境 svm-lab）：
    python lessons/11-over-fitting/src/supplementary_checks.py
输出：屏幕打印 + .tmp/lesson11/supplementary-checks.json。不修改课程目录中的任何文件。

各节对应报告位置：
  A WDBC 数据描述与单特征 AUC（第二节）        B null-omics 的 t 检验与 E4 第 0 轮（第二节、4.2）
  C repeated-patients 的组内 / 组间差异（第二节） D E1：200 次随机划分、5×5 CV、bootstrap（3.1）
  E E2：删除统计、W0099 等样本画像、跨划分检查（3.3）  F E3：标准化参数的差异（4.2）
  G E5：最近邻是否同一患者、15-近邻与逻辑回归（4.3）  H E6：理论值、Bonferroni 门槛、真实强弱候选（4.4）
  I E7：诊断与平移变化（第五节）                 J Hanley–McNeil 区间（7.2）
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path
import json

import numpy as np
import pandas as pd
from scipy.stats import norm, ttest_ind
from sklearn.feature_selection import f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import (GroupShuffleSplit, StratifiedKFold, cross_val_predict, train_test_split)
from sklearn.neighbors import KNeighborsClassifier, NearestNeighbors
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

REPO = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
LESSON = REPO / 'lessons' / '11-over-fitting'
sys.path.insert(0, str(LESSON / 'scripts'))
import run_experiments as R            # noqa: E402  只读取 SEED、load_wdbc 等，不运行实验

DATA = LESSON / 'data'
OUT = REPO / '.tmp' / 'lesson11'; OUT.mkdir(parents=True, exist_ok=True)
SEED = R.SEED
res = {}


def r(x, d=4):
    return float(np.round(x, d))


def section(t):
    print(f'\n===== {t} =====')


# ---------------- A WDBC ----------------
section('A  WDBC 数据描述与单特征 AUC')
w = pd.read_csv(DATA / 'wdbc.csv')
FEAT = [c for c in w.columns if c not in ('sample_id', 'malignant', 'split')]
C = w[FEAT].corr()
n_pairs = int(((C.abs() > 0.95).sum().sum() - len(FEAT)) // 2)
A = dict(
    pairs_abs_r_gt_095=n_pairs,
    r_mean_radius_mean_perimeter=r(C.loc['mean_radius', 'mean_perimeter'], 3),
    r_mean_radius_mean_area=r(C.loc['mean_radius', 'mean_area'], 3),
    r_worst_perimeter_worst_concave_points=r(C.loc['worst_perimeter', 'worst_concave_points'], 2),
    r_mean_perimeter_mean_concave_points=r(C.loc['mean_perimeter', 'mean_concave_points'], 2),
    mean_of_mean_area=r(w.mean_area.mean(), 1), mean_of_fractal_dimension_error=r(w.fractal_dimension_error.mean(), 4),
    all_benign_accuracy=r((w.malignant == 0).mean(), 3))
tr, va = w[w.split == 'train'], w[w.split == 'validation']
rows = []
for c in FEAT:
    a, b = roc_auc_score(tr.malignant, tr[c]), roc_auc_score(va.malignant, va[c])
    rows.append(dict(feature=c, train_auc=a, val_auc=b, strength=max(a, 1 - a)))
S = pd.DataFrame(rows).sort_values('strength', ascending=False).reset_index(drop=True)
rng = np.random.default_rng(SEED); ytr = tr.malignant.to_numpy()
noise = np.array([roc_auc_score(ytr, rng.normal(size=len(ytr))) for _ in range(3000)])
ns = np.maximum(noise, 1 - noise)
A.update(top_feature=S.feature[0], top_train_auc=r(S.train_auc[0], 3), top_val_auc=r(S.val_auc[0], 3),
         n_strength_ge_09=int((S.strength >= 0.9).sum()), n_strength_lt_06=int((S.strength < 0.6).sum()),
         weakest4=[(f, r(s, 3)) for f, s in zip(S.feature[-4:], S.strength[-4:])],
         noise_auc_sd=r(noise.std(), 3), noise_strength_95pct=r(np.percentile(ns, 95), 3),
         noise_best_of_300_median=r(np.median(ns.reshape(10, 300).max(1)), 3))
res['A_wdbc'] = A; print(json.dumps(A, ensure_ascii=False, indent=1))
print(S.head(5).round(3).to_string(index=False))

# ---------------- B null-omics ----------------
section('B  null-omics')
n = pd.read_csv(DATA / 'null-omics.csv'); G = n.filter(like='gene_').to_numpy(); y = n.y.to_numpy()
p = ttest_ind(G[y == 1], G[y == 0]).pvalue
y0 = np.random.default_rng(SEED).permutation(y)          # E4 第 0 轮的随机标签（与 e4() 相同）
_, p0 = f_classif(G, y0); top = np.sort(p0)[:R.K_SELECT]
B = dict(genes_p_lt_005=int((p < 0.05).sum()), expected_by_chance=0.05 * G.shape[1],
         e4_round0_top20_p_min=float(f'{top[0]:.2g}'), e4_round0_top20_p_max=float(f'{top[-1]:.2g}'))
res['B_null_omics'] = B; print(B)

# ---------------- C repeated-patients ----------------
section('C  repeated-patients')
rp = pd.read_csv(DATA / 'repeated-patients.csv'); M = rp.filter(like='marker_')
C_ = dict(within_patient_sd=r(rp.groupby('patient_id')[list(M.columns)].std().mean().mean(), 4),
          overall_sd=r(M.std().mean(), 3))
res['C_repeated'] = C_; print(C_)

# ---------------- D E1 ----------------
section('D  E1：200 次随机划分、5×5 CV、bootstrap')
X_all, y_all = w[FEAT].to_numpy(), w.malignant.to_numpy()
TR_ROWS = np.where(w.split.eq('train'))[0]
depths = [1, 2, 3, 5, None]
tr200, va200 = {d: [] for d in depths}, {d: [] for d in depths}
for s in range(200):
    a, b = train_test_split(np.arange(len(y_all)), test_size=0.3, stratify=y_all, random_state=s)
    for d in depths:
        m = DecisionTreeClassifier(max_depth=d, random_state=SEED).fit(X_all[a], y_all[a])
        tr200[d].append(roc_auc_score(y_all[a], m.predict_proba(X_all[a])[:, 1]))
        va200[d].append(roc_auc_score(y_all[b], m.predict_proba(X_all[b])[:, 1]))
diff = np.array(va200[2]) - np.array(va200[None])
D = dict(splits200={str(d): dict(train=r(np.mean(tr200[d]), 3), val=r(np.mean(va200[d]), 3)) for d in depths},
         depth2_minus_unlimited_mean=r(diff.mean(), 3), depth2_better_share=r((diff > 0).mean(), 2),
         diff_ge_0035_share=r((diff >= 0.035).mean(), 2),
         gap_depth2=r(np.mean(tr200[2]) - np.mean(va200[2]), 3), gap_unlimited=r(np.mean(tr200[None]) - np.mean(va200[None]), 3))
X_tr, X_val, y_tr, y_val = R.load_wdbc()
cv = {}
for d in R.DEPTHS:
    v = []
    for rep in range(5):
        for a, b in StratifiedKFold(5, shuffle=True, random_state=SEED + rep).split(X_tr, y_tr):
            m = DecisionTreeClassifier(max_depth=d, random_state=SEED).fit(X_tr[a], y_tr[a])
            v.append(roc_auc_score(y_tr[b], m.predict_proba(X_tr[b])[:, 1]))
    cv['unlimited' if d is None else str(d)] = dict(val=r(np.mean(v), 3), sd=r(np.std(v, ddof=1), 3))
D['cv5x5_training_part'] = cv
pv = DecisionTreeClassifier(max_depth=3, random_state=SEED).fit(X_tr, y_tr).predict_proba(X_val)[:, 1]
rng = np.random.default_rng(1); bs = []
for _ in range(2000):
    i = rng.integers(0, len(y_val), len(y_val))
    if len(set(y_val[i])) == 2:
        bs.append(roc_auc_score(y_val[i], pv[i]))
lo, hi = np.percentile(bs, [2.5, 97.5])
D['depth3_val_bootstrap95'] = [r(lo, 3), r(hi, 3)]; D['depth3_val_bootstrap_width'] = r(hi - lo, 3)
res['D_e1'] = D; print(json.dumps(D, indent=1))

# ---------------- E E2 ----------------
section('E  E2：删除统计、样本画像、跨划分检查')
dele = pd.read_csv(OUT / 'E2-case-deletion.csv') if (OUT / 'E2-case-deletion.csv').exists() \
    else pd.read_csv(LESSON / 'outputs' / 'results' / 'E2-case-deletion.csv')
base = dele.baseline_auc.iloc[0]; ch = dele[dele.mean_absolute_probability_change > 0]
E = dict(baseline=r(base, 3), changed=int(len(ch)), up=int((ch.validation_auc > base + 1e-12).sum()),
         down=int((ch.validation_auc < base - 1e-12).sum()), same=int((abs(ch.validation_auc - base) <= 1e-12).sum()),
         mean_auc_after_change=r(ch.validation_auc.mean(), 3))
trd = w.iloc[TR_ROWS]; Xt, yt = X_all[TR_ROWS], y_all[TR_ROWS]
oof = cross_val_predict(make_pipeline(StandardScaler(), LogisticRegression(max_iter=5000)), Xt, yt,
                        cv=StratifiedKFold(5, shuffle=True, random_state=SEED), method='predict_proba')[:, 1]
Z = StandardScaler().fit_transform(Xt); nn = NearestNeighbors(n_neighbors=6).fit(Z)
prof = {}
for i_tr in [69, 63, 153]:
    s = trd.iloc[i_tr]; lab = int(s.malignant); d_ = {}
    for c in ['worst_perimeter', 'worst_area', 'worst_concave_points', 'mean_concave_points']:
        own, oth = trd.loc[trd.malignant == lab, c], trd.loc[trd.malignant != lab, c]
        d_[c] = dict(value=r(s[c], 3), above_share_own_class=r((own < s[c]).mean(), 2), above_share_other_class=r((oth < s[c]).mean(), 2))
    idx = nn.kneighbors(Z[[i_tr]], return_distance=False)[0][1:]
    prof[s.sample_id] = dict(label='malignant' if lab else 'benign', features=d_, oof_logistic_p_malignant=r(oof[i_tr], 3),
                             nn5_labels=yt[idx].tolist(), max_abs_z=r(np.abs(Z[i_tr]).max(), 2))
E['profiles'] = prof


def deletion_effect(g, n_splits):
    out = []
    for s_ in range(n_splits):
        a, b = train_test_split(np.arange(len(y_all)), test_size=0.3, stratify=y_all, random_state=s_)
        if g not in a:
            continue
        full = DecisionTreeClassifier(random_state=SEED).fit(X_all[a], y_all[a]); a2 = a[a != g]
        drop = DecisionTreeClassifier(random_state=SEED).fit(X_all[a2], y_all[a2])
        out.append(roc_auc_score(y_all[b], drop.predict_proba(X_all[b])[:, 1]) - roc_auc_score(y_all[b], full.predict_proba(X_all[b])[:, 1]))
    return np.array(out)


d69 = deletion_effect(TR_ROWS[69], 200)
E['W0099_other_splits'] = dict(n=len(d69), mean=r(d69.mean(), 4), up=r((d69 > 0).mean(), 2), down=r((d69 < 0).mean(), 2),
                               any_change=r((d69 != 0).mean(), 2))
others = np.random.default_rng(7).choice(TR_ROWS, 15, replace=False)
eff = [deletion_effect(g, 120) for g in others]
E['15_random_samples'] = dict(mean=r(np.mean([e.mean() for e in eff]), 4), up=r(np.mean([(e > 0).mean() for e in eff]), 2),
                              down=r(np.mean([(e < 0).mean() for e in eff]), 2), any_change=r(np.mean([(e != 0).mean() for e in eff]), 2))
res['E_e2'] = E; print(json.dumps(E, ensure_ascii=False, indent=1))

# ---------------- F E3 ----------------
section('F  E3：标准化参数的差异')
Xa = np.vstack([X_tr, X_val])
F = dict(max_mean_shift_in_train_sd=r((np.abs(Xa.mean(0) - X_tr.mean(0)) / X_tr.std(0)).max(), 3),
         sd_ratio_min=r((Xa.std(0) / X_tr.std(0)).min(), 3), sd_ratio_max=r((Xa.std(0) / X_tr.std(0)).max(), 3))
res['F_e3'] = F; print(F)

# ---------------- G E5 ----------------
section('G  E5：最近邻、15-近邻与逻辑回归')
Xp, yp, gp = M.to_numpy(), rp.y.to_numpy(), rp.patient_id.to_numpy()
rows = []
for rep in range(10):
    sp = {'row': train_test_split(np.arange(len(rp)), test_size=0.3, stratify=yp, random_state=SEED + rep),
          'group': next(GroupShuffleSplit(1, test_size=0.3, random_state=SEED + rep).split(Xp, yp, gp))}
    for meth, (a, b) in sp.items():
        idx = KNeighborsClassifier(1).fit(Xp[a], yp[a]).kneighbors(Xp[b], 1, return_distance=False)[:, 0]
        row = dict(method=meth, nn_is_same_patient=(gp[a][idx] == gp[b]).mean(), val_rows_patient_seen=np.isin(gp[b], gp[a]).mean())
        for name, m in [('knn15', KNeighborsClassifier(15)), ('logistic', make_pipeline(StandardScaler(), LogisticRegression(max_iter=5000)))]:
            m.fit(Xp[a], yp[a])
            row[name + '_train'] = roc_auc_score(yp[a], m.predict_proba(Xp[a])[:, 1])
            row[name + '_val'] = roc_auc_score(yp[b], m.predict_proba(Xp[b])[:, 1])
        rows.append(row)
G5 = pd.DataFrame(rows).groupby('method').mean().round(3)
res['G_e5'] = G5.to_dict('index'); print(G5.T.to_string())

# ---------------- H E6 ----------------
section('H  E6：理论值、Bonferroni 门槛、真实强弱候选')
sd0 = np.sqrt((40 + 40 + 1) / (12 * 40 * 40)); rng = np.random.default_rng(0)
H = dict(null_auc_sd_80=r(sd0, 3),
         theory={k: r(0.5 + sd0 * rng.standard_normal((20000, k)).max(1).mean(), 3) for k in R.BUDGETS},
         bonferroni_bar_200=r(0.5 + norm.ppf(1 - 0.05 / 200) * sd0, 3))


def real_signal(n_hold, reps=100, K=200):
    out = []
    for rep in range(reps):
        g = np.random.default_rng(5000 + rep); d = g.uniform(0, 0.6, K); true = norm.cdf(d / np.sqrt(2))
        yh = g.permutation(np.tile([0, 1], n_hold // 2)); yf = g.permutation(np.tile([0, 1], 2000))
        hold = np.array([roc_auc_score(yh, dj * yh + g.normal(size=n_hold)) for dj in d]); k = hold.argmax()
        out.append(dict(holdout=hold[k], fresh=roc_auc_score(yf, d[k] * yf + g.normal(size=4000)), true=true[k],
                        best_true=true.max(), avg_true=true.mean()))
    return {kk: r(v, 3) for kk, v in pd.DataFrame(out).mean().items()}


H['real_signal_holdout80'] = real_signal(80); H['real_signal_holdout400'] = real_signal(400)
res['H_e6'] = H; print(json.dumps(H, indent=1))

# ---------------- I E7 ----------------
section('I  E7：诊断与平移变化')
rng7 = np.random.default_rng(SEED)   # 与 e7() 相同的种子和抽取顺序


def cohort(n_, flip=False, offset=0.0):
    yy = rng7.integers(0, 2, n_); d = yy + rng7.normal(0, 1.2, n_); s = (1 - yy if flip else yy) + rng7.normal(0, 0.2, n_)
    return np.column_stack([d, s]) + offset, yy


Xtr7, ytr7 = cohort(400); Xin7, yin7 = cohort(200); Xnew7, ynew7 = cohort(200, flip=True); Xoff7, yoff7 = cohort(200, offset=1.0)
I = {}
for name, cols in [('both_markers', [0, 1]), ('biological_only', [0])]:
    m = make_pipeline(StandardScaler(), LogisticRegression()).fit(Xtr7[:, cols], ytr7)
    f = lambda X, yy: r(roc_auc_score(yy, m.predict_proba(X[:, cols])[:, 1]), 4)
    I[name] = dict(train=f(Xtr7, ytr7), internal=f(Xin7, yin7), new_site=f(Xnew7, ynew7), coef=[r(c, 2) for c in m[-1].coef_[0]])
I['means'] = {nm: dict(orig_y0=r(Xin7[yin7 == 0, j].mean(), 2), orig_y1=r(Xin7[yin7 == 1, j].mean(), 2),
                       new_y0=r(Xnew7[ynew7 == 0, j].mean(), 2), new_y1=r(Xnew7[ynew7 == 1, j].mean(), 2))
              for j, nm in enumerate(['disease_marker', 'site_marker'])}
I['prevalence'] = dict(orig=r(yin7.mean(), 2), new=r(ynew7.mean(), 2))
I['single_feature_auc'] = {nm: dict(orig=r(roc_auc_score(yin7, Xin7[:, j]), 3), new=r(roc_auc_score(ynew7, Xnew7[:, j]), 3))
                           for j, nm in enumerate(['disease_marker', 'site_marker'])}
Dm = np.vstack([Xin7, Xnew7]); site = np.r_[np.zeros(200), np.ones(200)]
pd_ = cross_val_predict(LogisticRegression(), Dm, site, cv=StratifiedKFold(5, shuffle=True, random_state=1), method='predict_proba')[:, 1]
I['domain_classifier_auc'] = r(roc_auc_score(site, pd_), 3)
pn = cross_val_predict(make_pipeline(StandardScaler(), LogisticRegression()), Xnew7, ynew7,
                       cv=StratifiedKFold(5, shuffle=True, random_state=1), method='predict_proba')[:, 1]
I['refit_within_new_site_auc'] = r(roc_auc_score(ynew7, pn), 3)
mb = make_pipeline(StandardScaler(), LogisticRegression()).fit(Xtr7, ytr7)
I['offset_shift'] = dict(auc=r(roc_auc_score(yoff7, mb.predict_proba(Xoff7)[:, 1]), 3), accuracy=r(accuracy_score(yoff7, mb.predict(Xoff7)), 3),
                         internal_accuracy=r(accuracy_score(yin7, mb.predict(Xin7)), 3))
I['disease_marker_theoretical_auc'] = r(norm.cdf(1 / (1.2 * np.sqrt(2))), 3)
res['I_e7'] = I; print(json.dumps(I, indent=1))

# ---------------- J Hanley–McNeil ----------------
section('J  Hanley–McNeil：AUC = 0.8 时 95% 区间的半宽')


def hanley_halfwidth(auc, n1, n0):
    q1, q2 = auc / (2 - auc), 2 * auc ** 2 / (1 + auc)
    se = np.sqrt((auc * (1 - auc) + (n1 - 1) * (q1 - auc ** 2) + (n0 - 1) * (q2 - auc ** 2)) / (n1 * n0))
    return 1.96 * se


J = {f'{k}+{k}': r(hanley_halfwidth(0.8, k, k), 3) for k in [10, 15, 50]}
res['J_hanley'] = J; print(J)

(OUT / 'supplementary-checks.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
print(f'\nsaved {OUT / "supplementary-checks.json"}')
