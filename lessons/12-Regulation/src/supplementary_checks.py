"""第 12 讲补充核对脚本：
1. 复现讨论与报告中的所有派生统计量（WDBC 数据核对、E2 外层均值/SD、E3 区间宽度）；
2. 补充稳健性核对：20 次重复分层划分（seeds 0–19，与 E1 相同 341/114/114 比例与四模型设置），
   检验 E1 四模型测试 AUC 波动及 L1 在高度共线特征上的入选频率。
"""
import csv
import math
import statistics
import sys
from pathlib import Path

COURSE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = COURSE_DIR.parents[1]
WDBC_PATH = REPO_ROOT / "lessons" / "11-over-fitting" / "data" / "wdbc.csv"
RES_DIR = COURSE_DIR / "outputs" / "results"


def pearson(a, b):
    ma, mb = statistics.mean(a), statistics.mean(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    da = math.sqrt(sum((x - ma) ** 2 for x in a))
    db = math.sqrt(sum((y - mb) ** 2 for y in b))
    return num / (da * db)


def run_e1_repeat_stability(n_repeats=20):
    """20 次重复分层划分（seeds 0..n_repeats-1），与 E1 相同 341/114/114 比例和 4 个模型。"""
    import numpy as np
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import train_test_split

    sys.path.insert(0, str(COURSE_DIR / "scripts"))
    import run_experiments as orig  # 只读导入课程脚本

    orig.WDBC = WDBC_PATH
    X, y, features = orig.load_wdbc()
    specs = [("Nearly unregularized", 1e6), *((k, 1.0) for k in orig.RATIOS)]

    aucs = {name: [] for name, _ in specs}
    l1_counts = np.zeros(len(features), dtype=int)
    l1_nonzeros = []

    for seed in range(n_repeats):
        dev, test = train_test_split(np.arange(len(y)), test_size=0.2, stratify=y, random_state=seed)
        train, _ = train_test_split(dev, test_size=0.25, stratify=y[dev], random_state=seed)
        for name, c in specs:
            fitted = orig.model(name, c).fit(X[train], y[train])
            prob = fitted.predict_proba(X[test])[:, 1]
            aucs[name].append(float(roc_auc_score(y[test], prob)))
            if name == "L1":
                nz_mask = np.abs(fitted[-1].coef_[0]) > 1e-6
                l1_counts += nz_mask.astype(int)
                l1_nonzeros.append(int(nz_mask.sum()))

    print(f"\n=== 4. E1 稳健性核对（{n_repeats} 次重复分层划分，341 训练 / 114 测试） ===")
    stab_rows = []
    for name, _ in specs:
        vals = aucs[name]
        mean_v = statistics.mean(vals)
        sd_v = statistics.stdev(vals)
        print(f"{name:22s}: mean={mean_v:.4f}, sd={sd_v:.4f}, range=[{min(vals):.4f}, {max(vals):.4f}]")
        stab_rows.append(dict(model=name, n_repeats=n_repeats, mean_auc=mean_v, sd_auc=sd_v,
                              min_auc=min(vals), max_auc=max(vals)))

    diffs = [e - l for e, l in zip(aucs["Elastic Net"], aucs["L2"])]
    en_wins = sum(1 for d in diffs if d > 0)
    ties = sum(1 for d in diffs if d == 0)
    print(f"Paired diff (Elastic Net - L2): mean={statistics.mean(diffs):+.4f}, sd={statistics.stdev(diffs):.4f}, "
          f"EN>L2 in {en_wins}/{n_repeats} (ties={ties})")
    print(f"L1 nonzero count across {n_repeats} splits: mean={statistics.mean(l1_nonzeros):.2f}, "
          f"range=[{min(l1_nonzeros)}, {max(l1_nonzeros)}]")

    # 共线特征入选频率
    freq_rows = []
    for feat, cnt in zip(features, l1_counts):
        freq_rows.append(dict(feature=feat, selected_count=int(cnt), n_repeats=n_repeats,
                              selected_rate=cnt / n_repeats))
    collinear_watch = [
        "mean_radius", "mean_perimeter", "mean_area",
        "worst_radius", "worst_perimeter", "worst_area",
        "mean_concave_points", "worst_texture",
    ]
    print("L1 selected frequency on key / collinear features:")
    freq_map = {r["feature"]: r for r in freq_rows}
    for feat in collinear_watch:
        r = freq_map[feat]
        print(f"  {feat:22s}: {r['selected_count']:2d}/{n_repeats} ({r['selected_rate']:.0%})")
    always = sum(1 for r in freq_rows if r["selected_count"] == n_repeats)
    never = sum(1 for r in freq_rows if r["selected_count"] == 0)
    unstable = sum(1 for r in freq_rows if 0 < r["selected_count"] < n_repeats)
    print(f"All 30 features summary: always={always}, unstable(1..19)={unstable}, never={never}")

    with (RES_DIR / "supplementary-e1-stability.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(stab_rows[0]))
        w.writeheader()
        w.writerows(stab_rows)
    with (RES_DIR / "supplementary-l1-freq.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(freq_rows[0]))
        w.writeheader()
        w.writerows(freq_rows)


def main():
    print("=== 1. WDBC 数据核对 ===")
    with WDBC_PATH.open(encoding="utf-8-sig") as f:
        r = csv.DictReader(f)
        feats = [c for c in r.fieldnames if c not in {"sample_id", "malignant", "split"}]
        rows = list(r)
    y = [int(row["malignant"]) for row in rows]
    ids = [row["sample_id"] for row in rows]
    missing = sum(1 for row in rows for c in feats if row[c] == "" or row[c].lower() == "nan")
    spans = {c: (min(float(row[c]) for row in rows), max(float(row[c]) for row in rows)) for c in feats}
    max_f = max(feats, key=lambda c: spans[c][1] - spans[c][0])
    min_f = min(feats, key=lambda c: spans[c][1] - spans[c][0])
    r_vals = [float(row["mean_radius"]) for row in rows]
    p_vals = [float(row["mean_perimeter"]) for row in rows]
    a_vals = [float(row["mean_area"]) for row in rows]
    print(f"n={len(rows)}, unique_ids={len(set(ids))}, n_features={len(feats)}, missing={missing}")
    print(f"malignant=1: {sum(y)} ({sum(y)/len(y):.4%}), malignant=0: {len(y)-sum(y)} ({1-sum(y)/len(y):.4%})")
    print(f"max_span: {max_f} [{spans[max_f][0]}, {spans[max_f][1]}]")
    print(f"min_span: {min_f} [{spans[min_f][0]}, {spans[min_f][1]}]")
    print(f"corr(mean_radius, mean_perimeter)={pearson(r_vals, p_vals):.4f}, corr(mean_radius, mean_area)={pearson(r_vals, a_vals):.4f}")

    print("\n=== 2. E2 普通 5 折 vs 嵌套 CV 外层汇总 ===")
    with (RES_DIR / "E2-cv-grid.csv").open(encoding="utf-8-sig") as f:
        grid_rows = list(csv.DictReader(f))
    best = [r for r in grid_rows if r["selected"] == "1"][0]
    best_mean, best_sd = float(best["mean_auc"]), float(best["sd_auc"])

    with (RES_DIR / "E2-nested-folds.csv").open(encoding="utf-8-sig") as f:
        nest_rows = list(csv.DictReader(f))
    outer = [float(r["outer_auc"]) for r in nest_rows]
    inner = [float(r["inner_best_auc"]) for r in nest_rows]
    configs = [(r["model"], r["C"]) for r in nest_rows]
    outer_mean = statistics.mean(outer)
    outer_sd = statistics.stdev(outer)
    inner_mean = statistics.mean(inner)
    inner_sd = statistics.stdev(inner)
    print(f"Non-nested best: {best['model']} C={best['C']} mean={best_mean:.6f} sd={best_sd:.6f}")
    print(f"Nested inner mean={inner_mean:.6f} sd={inner_sd:.6f}")
    print(f"Nested outer mean={outer_mean:.6f} sd(ddof=1)={outer_sd:.6f}")
    print(f"Diff (non-nested - nested_outer) = {best_mean - outer_mean:+.6f}")
    print(f"Unique outer-fold selected configs ({len(set(configs))}/5): {configs}")

    print("\n=== 3. E3 阈值核算与 Bootstrap 区间宽度 ===")
    with (RES_DIR / "E3-metrics.csv").open(encoding="utf-8-sig") as f:
        m = list(csv.DictReader(f))[0]
    tp, fn, tn, fp = int(m["tp"]), int(m["fn"]), int(m["tn"]), int(m["fp"])
    print(f"n={m['n']}, positives={m['positives']}, TP={tp}, FN={fn}, TN={tn}, FP={fp}")
    print(f"Sens={tp}/{tp+fn}={tp/(tp+fn):.6f}, Spec={tn}/{tn+fp}={tn/(tn+fp):.6f}")
    with (RES_DIR / "E3-bootstrap.csv").open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            est, lo, hi = float(row["estimate"]), float(row["ci_low"]), float(row["ci_high"])
            print(f"{row['metric']:12s}: {est:.4f} [{lo:.4f}, {hi:.4f}] (width={hi-lo:.4f})")

    run_e1_repeat_stability(n_repeats=20)


if __name__ == "__main__":
    main()
