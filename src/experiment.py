"""実験の再現のための乱数シードの固定と、実行の記録・再現。

実行の記録は experiments/runs/<日時>-<名前>/ に保存する:
- config.yaml: 実行に使った設定（そのまま再実行できる）
- meta.json: 実行したモジュール、シード、Git のコミット、データのハッシュ、モデル
- results.csv: 評価結果（再現の確認に使う）
- timings.csv: 学習・推論の時間（実行ごとに変わるため、再現の確認には使わない）

再現: uv run python -m src.experiment reproduce experiments/runs/<日時>-<名前>
保存した設定で同じモジュールの run(config) をもう一度実行し、results.csv と一致するかを確かめる。
"""

import importlib
import json
import random
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import yaml

from src.data.download import sha256_file

RUNS_DIR = Path("experiments/runs")


def set_seed(seed: int) -> None:
    """Python・NumPy・PyTorch の乱数シードを固定する。環境（Gymnasium）は reset(seed=) で渡す。"""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def git_commit() -> dict:
    """現在のコミットと、追跡中のファイルに未コミットの変更があるか。"""
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return {"commit": commit, "dirty": bool(status)}


def make_run_dir(name: str) -> Path:
    """実行の記録のディレクトリを作る。

    同じ秒に同じ名前の実行があれば末尾に -2, -3, ... を付ける。
    既存のディレクトリは使わない（ほかの実行の記録を上書きしないため）。
    """
    base = RUNS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-{name}"
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    run_dir = base
    number = 1
    while True:
        try:
            run_dir.mkdir()
            return run_dir
        except FileExistsError:
            number += 1
            run_dir = base.with_name(f"{base.name}-{number}")


def save_run(
    name: str,
    module: str,
    config: dict,
    data_files: list[Path],
    models: dict[str, str],
    results: pd.DataFrame,
    timings: pd.DataFrame,
) -> Path:
    """実行の記録を保存し、保存先を返す。"""
    run_dir = make_run_dir(name)
    with open(run_dir / "config.yaml", "w", encoding="utf-8") as f:
        yaml.safe_dump(config, f, allow_unicode=True, sort_keys=False)
    meta = {
        "module": module,
        "seed": config["seed"],
        "git": git_commit(),
        "data_sha256": {str(path): sha256_file(path) for path in data_files},
        "models": models,
    }
    with open(run_dir / "meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    results.to_csv(run_dir / "results.csv", lineterminator="\n")
    timings.to_csv(run_dir / "timings.csv", lineterminator="\n")
    return run_dir


def reproduce(run_dir: Path) -> bool:
    """保存した設定でもう一度実行し、評価結果が一致すれば True を返す。"""
    with open(run_dir / "config.yaml", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    with open(run_dir / "meta.json", encoding="utf-8") as f:
        meta = json.load(f)

    # 一致しない場合に原因を探せるよう、コードとデータの違いを先に表示する
    if git_commit()["commit"] != meta["git"]["commit"]:
        print(f"注意: 記録したコミット {meta['git']['commit']} と現在のコミットが違います")
    for path, expected in meta["data_sha256"].items():
        if sha256_file(path) != expected:
            print(f"注意: データ {path} のハッシュが記録と違います")

    set_seed(config["seed"])
    results, _ = importlib.import_module(meta["module"]).run(config)
    expected = (run_dir / "results.csv").read_text(encoding="utf-8")
    return results.to_csv(lineterminator="\n") == expected


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "reproduce":
        sys.exit("使い方: uv run python -m src.experiment reproduce <実行の記録のディレクトリ>")
    if reproduce(Path(sys.argv[2])):
        print("評価結果は記録と一致しました")
    else:
        sys.exit("評価結果が記録と一致しません")
