"""第 12 讲：运行一个实验或全部实验。WDBC 数据复用第 11 讲随仓库提供的 CSV。"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, confusion_matrix, roc_auc_score
from sklearn.model_selection import GridSearchCV, StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


COURSE = Path(__file__).resolve().parents[1]
ROOT = COURSE.parents[2]
WDBC = COURSE.parent / '11. Over-fitting' / 'data' / 'wdbc.csv'
SEED = 42
THRESHOLD = 0.5
RATIOS = {'L1': 1.0, 'L2': 0.0, 'Elastic Net': 0.5}
C_GRID = [0.01, 0.1, 1.0, 10.0]
PATH_C = [0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 100.0]
CALIBRATION_C = {'Nearly unregularized': 1e6, 'L2 C=1': 1.0, 'L2 C=0.01': 0.01}
N_BOOTSTRAP = 2000


def write_csv(out, name, rows):
    with (out / name).open('w', newline='', encoding='utf-8-sig') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def load_wdbc():
    with WDBC.open(newline='', encoding='utf-8-sig') as file:
        reader = csv.DictReader(file)
        features = [name for name in reader.fieldnames if name not in {'sample_id', 'malignant', 'split'}]
        rows = list(reader)
    X = np.array([[float(row[name]) for name in features] for row in rows])
    y = np.array([int(row['malignant']) for row in rows])
    return X, y, features


def split_wdbc(y):
    develop, test = train_test_split(np.arange(len(y)), test_size=0.2, stratify=y, random_state=SEED)
    train, validation = train_test_split(develop, test_size=0.25, stratify=y[develop], random_state=SEED)
    assert not (set(train) & set(validation) or set(develop) & set(test))
    return train, validation, develop, test


def model(kind, c):
    ratio = 0.0 if kind == 'Nearly unregularized' else RATIOS[kind]
    return make_pipeline(StandardScaler(), LogisticRegression(
        C=c, l1_ratio=ratio, solver='lbfgs' if ratio == 0 else 'saga',
        max_iter=10000, random_state=SEED,
    ))


def scores(y, probability):
    tn, fp, fn, tp = confusion_matrix(y, probability >= THRESHOLD, labels=[0, 1]).ravel()
    return dict(n=len(y), positives=int(y.sum()), auc=roc_auc_score(y, probability),
                sensitivity=tp/(tp+fn), specificity=tn/(tn+fp),
                brier=brier_score_loss(y, probability), tp=tp, fp=fp, tn=tn, fn=fn)


def e1(out):
    X, y, features = load_wdbc()
    train, validation, _, test = split_wdbc(y)
    specs = [('Nearly unregularized', 1e6), *((kind, 1.0) for kind in RATIOS)]
    comparison, coefficients = [], []
    for kind, c in specs:
        fitted = model(kind, c).fit(X[train], y[train])
        weights = fitted[-1].coef_[0]
        nonzero = np.abs(weights) > 1e-6
        for name, weight, included in zip(features, weights, nonzero):
            coefficients.append(dict(model=kind, feature=name, coefficient=weight, nonzero=int(included)))
        for role, indices in [('train', train), ('validation', validation), ('locked_test', test)]:
            probability = fitted.predict_proba(X[indices])[:, 1]
            comparison.append(dict(model=kind, C=c, split=role, nonzero=int(nonzero.sum()),
                                   mean_abs_coefficient=float(np.abs(weights).mean()), **scores(y[indices], probability)))
    write_csv(out, 'E1-comparison.csv', comparison)
    write_csv(out, 'E1-coefficients.csv', coefficients)
    # Regularization path: fit on train, read the validation split.
    path = []
    for kind in ('L1', 'L2'):
        for c in PATH_C:
            fitted = model(kind, c).fit(X[train], y[train])
            weights = fitted[-1].coef_[0]
            path.append(dict(model=kind, C=c, nonzero=int((np.abs(weights) > 1e-6).sum()),
                             mean_abs_coefficient=float(np.abs(weights).mean()),
                             train_auc=roc_auc_score(y[train], fitted.predict_proba(X[train])[:, 1]),
                             validation_auc=roc_auc_score(y[validation], fitted.predict_proba(X[validation])[:, 1])))
    write_csv(out, 'E1-path.csv', path)


def search(X, y, cv, grid):
    # GridSearchCV clones and fits the whole pipeline in each training fold.
    return GridSearchCV(model('L2', 1.0), grid, cv=cv, scoring='roc_auc', error_score='raise').fit(X, y)


def parameters(config):
    ratio = config['logisticregression__l1_ratio']
    return dict(model=next(kind for kind, value in RATIOS.items() if value == ratio), C=config['logisticregression__C'])


def e2(out, c_grid):
    X, y, _ = load_wdbc()
    _, _, develop, _ = split_wdbc(y)
    X, y = X[develop], y[develop]
    grid = [dict(logisticregression__l1_ratio=[ratio], logisticregression__C=c_grid,
                 logisticregression__solver=['lbfgs' if ratio == 0 else 'saga']) for ratio in RATIOS.values()]
    outer = StratifiedKFold(5, shuffle=True, random_state=SEED)
    # Same five partitions for the non-nested comparison and outer evaluation.
    whole = search(X, y, outer, grid)
    summary = []
    for idx, config in enumerate(whole.cv_results_['params']):
        fold_scores = [whole.cv_results_[f'split{i}_test_score'][idx] for i in range(5)]
        summary.append(dict(**parameters(config), mean_auc=float(np.mean(fold_scores)),
                            sd_auc=float(np.std(fold_scores, ddof=1)), selected=int(idx == whole.best_index_)))
    write_csv(out, 'E2-cv-grid.csv', summary)
    outer_rows = []
    for fold, (fit, assess) in enumerate(outer.split(X, y), 1):
        inner = StratifiedKFold(4, shuffle=True, random_state=SEED + fold)
        result = search(X[fit], y[fit], inner, grid)
        probability = result.predict_proba(X[assess])[:, 1]
        outer_rows.append(dict(fold=fold, n_train=len(fit), n_outer=len(assess),
                               **parameters(result.best_params_), inner_best_auc=result.best_score_,
                               outer_auc=roc_auc_score(y[assess], probability)))
    write_csv(out, 'E2-nested-folds.csv', outer_rows)


def calibration_bins(y, probability):
    rows = []
    index = np.minimum((probability * 5).astype(int), 4)
    for bucket in range(5):
        mask = index == bucket
        rows.append(dict(lower=bucket/5, upper=(bucket+1)/5, n=int(mask.sum()), positives=int(y[mask].sum()),
                         mean_probability=float(probability[mask].mean()) if mask.any() else '',
                         observed_fraction=float(y[mask].mean()) if mask.any() else ''))
    return rows


def e3(out):
    X, y, _ = load_wdbc()
    train, _, develop, test = split_wdbc(y)
    # Calibration needs enough cases per bin: use 5-fold out-of-fold predictions on the 455 development cases.
    folds = StratifiedKFold(5, shuffle=True, random_state=SEED)
    calibration = []
    for label, c in CALIBRATION_C.items():
        oof = cross_val_predict(model('L2', c), X[develop], y[develop], cv=folds, method='predict_proba')[:, 1]
        for row in calibration_bins(y[develop], oof):
            calibration.append(dict(model=label, C=c, auc=roc_auc_score(y[develop], oof),
                                    brier=brier_score_loss(y[develop], oof), **row))
    # Prespecified L2 arm from E1, independent of E1 test rankings or E2 selections.
    probability = model('L2', 1.0).fit(X[train], y[train]).predict_proba(X[test])[:, 1]
    y = y[test]
    observed = scores(y, probability)
    rng = np.random.default_rng(SEED)
    samples = []
    while len(samples) < N_BOOTSTRAP:
        sample = rng.integers(0, len(y), len(y))
        if np.unique(y[sample]).size == 2:
            samples.append(scores(y[sample], probability[sample]))
    write_csv(out, 'E3-metrics.csv', [observed])
    write_csv(out, 'E3-bootstrap.csv', [dict(metric=key, estimate=observed[key],
              ci_low=np.quantile([sample[key] for sample in samples], 0.025),
              ci_high=np.quantile([sample[key] for sample in samples], 0.975), n_bootstrap=len(samples))
              for key in ['auc', 'sensitivity', 'specificity', 'brier']])
    write_csv(out, 'E3-calibration.csv', calibration)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment', choices=['all', 'E1', 'E2', 'E3'], default='all')
    parser.add_argument('--c-grid', nargs='+', type=float, default=None)
    args = parser.parse_args()
    c_grid = C_GRID if args.c_grid is None else args.c_grid
    if any(not np.isfinite(c) or c <= 0 for c in c_grid) or len(set(c_grid)) != len(c_grid):
        parser.error('--c-grid needs unique, finite, positive values')
    if args.c_grid is not None and args.experiment not in ('all', 'E2'):
        parser.error('--c-grid applies to E2')
    out = ROOT / '.tmp' / 'lesson12' / 'default'
    if args.c_grid is not None:
        # Keep the default output and each investigation separate.
        out = out.with_name(f'C-{"_".join(map(str, c_grid))}')
    out.mkdir(parents=True, exist_ok=True)
    experiments = {'E1': lambda: e1(out), 'E2': lambda: e2(out, c_grid),
                   'E3': lambda: e3(out)}
    for name, run in experiments.items():
        if args.experiment in ('all', name):
            print(f'Running {name}...', flush=True)
            run()
    (out / 'run-settings.json').write_text(json.dumps(dict(seed=SEED, c_grid=c_grid,
                                                           sklearn=sklearn.__version__, numpy=np.__version__),
                                                      indent=2) + '\n', encoding='utf-8')
    print(out)


if __name__ == '__main__':
    main()
