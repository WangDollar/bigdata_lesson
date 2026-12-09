"""第 12 讲学生包装运行脚本：只读导入老师原始 scripts/run_experiments.py，
不修改课程原文件，仅在运行时修正 WDBC 数据路径和仓库内 .tmp/lesson12/ 输出路径。"""
import argparse
import json
import sys
from pathlib import Path

COURSE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = COURSE_DIR.parents[1]
sys.path.insert(0, str(COURSE_DIR / "scripts"))

import numpy as np
import sklearn
import run_experiments as orig  # 只读导入课程脚本


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", choices=["E1", "E2", "E3", "all"], required=True)
    parser.add_argument("--c-grid", nargs="+", type=float, default=None)
    args = parser.parse_args()

    # 运行时覆写路径（不改动老师原脚本）
    orig.WDBC = REPO_ROOT / "lessons" / "11-over-fitting" / "data" / "wdbc.csv"
    orig.ROOT = REPO_ROOT

    c_grid = orig.C_GRID if args.c_grid is None else args.c_grid
    out = REPO_ROOT / ".tmp" / "lesson12" / "default"
    if args.c_grid is not None:
        out = out.with_name(f'C-{"_".join(map(str, c_grid))}')
    out.mkdir(parents=True, exist_ok=True)

    experiments = {
        "E1": lambda: orig.e1(out),
        "E2": lambda: orig.e2(out, c_grid),
        "E3": lambda: orig.e3(out),
    }
    for name, fn in experiments.items():
        if args.experiment in ("all", name):
            print(f"Running {name}...", flush=True)
            fn()

    (out / "run-settings.json").write_text(
        json.dumps(
            dict(
                seed=orig.SEED,
                c_grid=c_grid,
                sklearn=sklearn.__version__,
                numpy=np.__version__,
                python=sys.version.split()[0],
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Saved to {out}")


if __name__ == "__main__":
    main()
