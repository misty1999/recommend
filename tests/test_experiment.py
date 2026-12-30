import json
import random
from datetime import datetime

import numpy as np
import pandas as pd
import torch

from src import experiment
from src.experiment import make_run_dir, reproduce, save_run, set_seed

# 再現の確認で呼び出す、乱数を使う小さな実行モジュール
RUNNER = """
import numpy as np
import pandas as pd


def run(config):
    results = pd.DataFrame({"model": {"score": round(float(np.random.rand()), 6) + config["k"]}})
    return results, pd.DataFrame({"model": {"time": 0.1}})
"""


def test_set_seed_fixes_random_numbers():
    set_seed(0)
    first = (random.random(), np.random.rand(), torch.rand(1).item())
    set_seed(0)
    assert (random.random(), np.random.rand(), torch.rand(1).item()) == first


def test_save_run_and_reproduce(tmp_path, monkeypatch):
    monkeypatch.setattr(experiment, "RUNS_DIR", tmp_path / "runs")
    (tmp_path / "fake_runner.py").write_text(RUNNER, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    data = tmp_path / "data.csv"
    data.write_text("a\n1\n", encoding="utf-8")
    config = {"seed": 3, "k": 10}

    import fake_runner

    set_seed(config["seed"])
    results, timings = fake_runner.run(config)
    run_dir = save_run("test", "fake_runner", config, [data], {"model": "Fake"}, results, timings)

    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    assert meta["seed"] == 3
    assert meta["models"] == {"model": "Fake"}
    assert len(meta["git"]["commit"]) == 40
    assert list(meta["data_sha256"]) == [str(data)]
    assert reproduce(run_dir)

    # 記録した結果と違えば一致しない
    pd.DataFrame({"model": {"score": 0.0}}).to_csv(run_dir / "results.csv", lineterminator="\n")
    assert not reproduce(run_dir)


def test_make_run_dir_does_not_reuse_existing_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(experiment, "RUNS_DIR", tmp_path / "runs")

    # 時刻を固定して、同じ秒の実行を再現する
    class FixedDatetime:
        @staticmethod
        def now():
            return datetime(2026, 12, 31, 0, 0, 0)

    monkeypatch.setattr(experiment, "datetime", FixedDatetime)

    names = [make_run_dir("evaluate").name for _ in range(3)]

    assert names == [
        "20261231-000000-evaluate",
        "20261231-000000-evaluate-2",
        "20261231-000000-evaluate-3",
    ]
