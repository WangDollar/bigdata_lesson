"""第 12 讲 Q4 补充实验：在真实的小样本高维数据上检验验证方案里的设计选择。

数据：第 4 讲的 120 位神经母细胞瘤患者 RNA-seq 表达矩阵（GEO GSE49711，高危分组为标签），
取方差最大的 5,000 个基因（方差用全部患者的表达值计算，不用标签，不引入标签泄露）。
cohort120.npz 体积大未入库，需自行放到 lessons/04-high-dimension-reduction/data/。

S2-A  特征筛选放在 CV 之外还是之内（真标签与随机标签）
S2-B  120×5000 上普通 5 折择优与嵌套 CV 的差距
S2-C  只留 24 人做测试集时，AUC 和敏感度有多不稳
"""
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GridSearchCV, StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
COURSE_DIR = Path(__file__).resolve().parents[1]
DATA = COURSE_DIR.parents[0] / "04-high-dimension-reduction" / "data" / "cohort120.npz"
RES = COURSE_DIR / "outputs" / "results"
SEED = 42
N_GENES = 5000


def load():
    d = np.load(DATA, allow_pickle=True)
    X, y = d["X"], d["y"].astype(int)
    keep = np.argsort(X.var(axis=0))[::-1][:N_GENES]
    return X[:, keep], y


def lr(penalty, c):
    kw = dict(solver="saga", max_iter=3000, tol=1e-3, C=c, random_state=SEED)
    if penalty == "l2":
        return LogisticRegression(penalty="l2", **kw)
    if penalty == "l1":
        return LogisticRegression(penalty="l1", **kw)
    return LogisticRegression(penalty="elasticnet", l1_ratio=0.5, **kw)


def s2a(X, y, n_perm=20, k=50):
    rows = []
    cv = StratifiedKFold(5, shuffle=True, random_state=SEED)
    for name, labels in [("真标签", [y])] + [("随机标签", [np.random.RandomState(s).permutation(y) for s in range(n_perm)])]:
        leak, proper = [], []
        for yy in labels:
            sel = SelectKBest(f_classif, k=k).fit(X, yy)          # 用了全部 120 人的标签
            Xs = StandardScaler().fit_transform(sel.transform(X))
            p = cross_val_predict(LogisticRegression(C=1.0, max_iter=2000), Xs, yy, cv=cv, method="predict_proba")[:, 1]
            leak.append(roc_auc_score(yy, p))
            pipe = Pipeline([("sel", SelectKBest(f_classif, k=k)), ("sc", StandardScaler()),
                             ("lr", LogisticRegression(C=1.0, max_iter=2000))])
            p = cross_val_predict(pipe, X, yy, cv=cv, method="predict_proba")[:, 1]
            proper.append(roc_auc_score(yy, p))
        rows.append(dict(labels=name, n_runs=len(labels), outside_cv_auc=np.mean(leak), inside_cv_auc=np.mean(proper),
                         outside_sd=np.std(leak, ddof=1) if len(leak) > 1 else np.nan,
                         inside_sd=np.std(proper, ddof=1) if len(proper) > 1 else np.nan))
    return pd.DataFrame(rows)


def s2b(X, y, repeats=3):
    grid = [(p, c) for p in ("l1", "l2", "elasticnet") for c in (0.001, 0.01, 0.1, 1.0)]
    pipe = Pipeline([("sc", StandardScaler()), ("lr", lr("l2", 1.0))])
    pg = [dict(lr=[lr("l1", 1.0)], lr__C=[0.001, 0.01, 0.1, 1.0]),
          dict(lr=[lr("l2", 1.0)], lr__C=[0.001, 0.01, 0.1, 1.0]),
          dict(lr=[lr("elasticnet", 1.0)], lr__C=[0.001, 0.01, 0.1, 1.0])]
    rows, folds = [], []
    for r in range(repeats):
        outer = StratifiedKFold(5, shuffle=True, random_state=SEED + r)
        plain = {}
        for tr, te in outer.split(X, y):
            pass
        # 普通 5 折：每组配置的 5 折均值，取最高
        scores = {g: [] for g in grid}
        nested = []
        for f, (tr, te) in enumerate(outer.split(X, y), 1):
            for p, c in grid:
                m = Pipeline([("sc", StandardScaler()), ("lr", lr(p, c))]).fit(X[tr], y[tr])
                scores[(p, c)].append(roc_auc_score(y[te], m.predict_proba(X[te])[:, 1]))
            gs = GridSearchCV(pipe, pg, scoring="roc_auc", cv=StratifiedKFold(4, shuffle=True, random_state=SEED + r), n_jobs=-1).fit(X[tr], y[tr])
            auc = roc_auc_score(y[te], gs.predict_proba(X[te])[:, 1])
            nested.append(auc)
            best = gs.best_estimator_.named_steps["lr"]
            folds.append(dict(repeat=r, fold=f, penalty=best.penalty, C=best.C, inner_best_auc=gs.best_score_, outer_auc=auc))
        means = {g: np.mean(v) for g, v in scores.items()}
        bg = max(means, key=means.get)
        rows.append(dict(repeat=r, plain_best=f"{bg[0]} C={bg[1]}", plain_best_auc=means[bg],
                         nested_outer_auc=np.mean(nested), nested_outer_sd=np.std(nested, ddof=1),
                         gap=means[bg] - np.mean(nested)))
    return pd.DataFrame(rows), pd.DataFrame(folds)


def s2c(X, y, n_split=100):
    rng = np.random.RandomState(SEED)
    rows = []
    for s in range(n_split):
        tr, te = train_test_split(np.arange(len(y)), test_size=0.2, stratify=y, random_state=s)
        m = Pipeline([("sc", StandardScaler()), ("lr", lr("l2", 0.01))]).fit(X[tr], y[tr])
        p = m.predict_proba(X[te])[:, 1]
        yt = y[te]
        pred = p >= 0.5
        sens = (pred & (yt == 1)).sum() / max((yt == 1).sum(), 1)
        # 24 人上的 Bootstrap 区间宽度（敏感度）
        bs = []
        for _ in range(500):
            i = rng.randint(0, len(te), len(te))
            if (yt[i] == 1).sum() == 0:
                continue
            bs.append(((pred[i]) & (yt[i] == 1)).sum() / (yt[i] == 1).sum())
        rows.append(dict(split=s, n_test=len(te), positives=int((yt == 1).sum()), auc=roc_auc_score(yt, p),
                         sensitivity=sens, sens_ci_width=np.percentile(bs, 97.5) - np.percentile(bs, 2.5)))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    which = sys.argv[1:] or ["a", "b", "c"]
    X, y = load()
    print("X", X.shape, "阳性", int(y.sum()), "阴性", int((1 - y).sum()), "sklearn", sklearn.__version__, flush=True)
    if "a" in which:
        d = s2a(X, y); d.to_csv(RES / "supplementary-q4-screening.csv", index=False, encoding="utf-8-sig"); print(d.to_string(), flush=True)
    if "b" in which:
        d, f = s2b(X, y); d.to_csv(RES / "supplementary-q4-nested.csv", index=False, encoding="utf-8-sig")
        f.to_csv(RES / "supplementary-q4-nested-folds.csv", index=False, encoding="utf-8-sig"); print(d.to_string(), f.to_string(), flush=True)
    if "c" in which:
        d = s2c(X, y); d.to_csv(RES / "supplementary-q4-holdout24.csv", index=False, encoding="utf-8-sig")
        print(d.describe().to_string(), flush=True)
