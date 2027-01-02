"""学習による順位付け（LTR）の学習と、訪問済み除外の評価（docs/ltr.md）。

使い方: uv run python -m src.evaluation.ltr [--config configs/evaluation.yaml]
実行のたびに、設定・結果などを experiments/runs/ に保存する（src/experiment.py）
- 内部分割 k（1 が最も新しい）: 評価期間 [end_k - fold_days, end_k)、
  end_k = 評価期間の最初の時刻 - fold_days (k - 1) 日。それより前の訓練データで候補と特徴を作る
- 順位付けのモデル（LightGBM の lambdarank）は、設定（grid）ごと・乱数の種（seeds）ごとに、
  内部分割 1 で早期終了して回数を決め、全内部分割で学び直して評価期間の候補を採点する。
  全部のモデルの点数を行の中の順位の割合にして平均したものを「LTR」とする。
  評価期間の正解は学習にも回数の決定にも使わない
- 評価する行は src/evaluation/evaluate.py の訪問済み除外と同じ（正解が履歴にない行）。
  正解が候補にない行は外れとして数える
"""

import time

import lightgbm as lgb
import numpy as np
import pandas as pd

from src.data.split import filter_train, mark_known
from src.evaluation.evaluate import data_files
from src.evaluation.metrics import hit_rate, ndcg, reciprocal_rank
from src.models.ltr.features import build

KS = [5, 10]
NOT_FEATURES = ["sid", "userid", "cand", "label"]


def inner_folds(train: pd.DataFrame, start: pd.Timestamp, ltr: dict) -> dict:
    """内部分割ごとの (学習に使う訓練データ, 評価期間)。"""
    folds = {}
    for k in range(1, ltr["n_folds"] + 1):
        end = start - pd.Timedelta(days=ltr["fold_days"] * (k - 1))
        cut = end - pd.Timedelta(days=ltr["fold_days"])
        part = filter_train(train[train["datetime"] < cut], ltr["min_place"], ltr["min_user"])
        period = train[(train["datetime"] >= cut) & (train["datetime"] < end)]
        folds[k] = (part, mark_known(period, part))
    return folds


def to_dataset(df: pd.DataFrame, feats: list[str]) -> lgb.Dataset:
    df = df.sort_values("sid", kind="stable")
    group = df.groupby("sid", sort=False).size().to_numpy()
    return lgb.Dataset(df[feats], df["label"].astype(int), group=group, free_raw_data=False)


def ranks(df: pd.DataFrame, score: np.ndarray) -> pd.DataFrame:
    """行（sid）ごとの正解の順位（候補にないか k より下なら None）とユーザー。"""
    df = df[["sid", "userid", "label"]].assign(score=score)
    df = df.sort_values(["sid", "score"], ascending=[True, False], kind="stable")
    df["rank"] = df.groupby("sid").cumcount() + 1
    out = df.groupby("sid")["userid"].first().to_frame()
    rank = df[df["label"]].set_index("sid")["rank"].reindex(out.index)
    # None を NaN にしないよう object 型にする（指標の関数は None を外れとして扱う）
    values = [int(x) if x <= max(KS) else None for x in rank.fillna(np.inf)]
    out["rank"] = pd.Series(values, index=out.index, dtype=object)
    return out


def average_rank(df: pd.DataFrame, scores: list[np.ndarray]) -> np.ndarray:
    """複数のモデルの点数を、行（sid）の中の順位の割合（0〜1、大きいほど上位）にして平均する。"""
    pct = [df[["sid"]].assign(s=s).groupby("sid")["s"].rank(pct=True) for s in scores]
    return np.mean(pct, axis=0)


def hit10_macro(df: pd.DataFrame, score: np.ndarray) -> float:
    r = ranks(df, score)
    hit = r["rank"].map(lambda rank: hit_rate(rank, 10))
    return round(hit.groupby(r["userid"]).mean().mean(), 4)


def summarize(r: pd.DataFrame) -> dict:
    """evaluate.py の訪問済み除外と同じ指標（マクロ平均とマイクロ平均）。"""
    metrics = pd.DataFrame({"userid": r["userid"]})
    for n in KS:
        metrics[f"hit@{n}"] = r["rank"].map(lambda rank, n=n: hit_rate(rank, n))
        metrics[f"ndcg@{n}"] = r["rank"].map(lambda rank, n=n: ndcg(rank, n))
    metrics["mrr"] = r["rank"].map(reciprocal_rank)
    names = [*[f"{m}@{n}" for m in ["hit", "ndcg"] for n in KS], "mrr"]
    macro = metrics.groupby("userid")[names].mean().mean()
    micro = metrics[names].mean()
    summary = {"評価ユーザー": r["userid"].nunique(), "予測件数": len(r)}
    for m in names:
        summary[f"訪問済み除外・{m}（マクロ）"] = round(macro[m], 4)
        summary[f"訪問済み除外・{m}（マイクロ）"] = round(micro[m], 4)
    return summary


def run(config: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """評価結果と、学習・推論の時間（実行ごとに変わる）を返す。"""
    ltr = config["ltr"]
    places_path, train_path, period_path = data_files(config)
    places = pd.read_csv(places_path).set_index("placeid")
    train = pd.read_csv(train_path, parse_dates=["datetime"])
    period = pd.read_csv(period_path, parse_dates=["datetime"])
    rng = np.random.default_rng(config["seed"])

    def features(part, fold_period, name):
        return build(
            part, fold_period, places, config["geomf"], config["seed"], ltr["pool_size"], name
        )

    # 内部分割の候補と特徴。学習には、正解が候補にある行の、正例と一部の負例だけを使う
    start = time.perf_counter()
    train_folds = {}
    holdout = None
    for k, (part, fold_period) in inner_folds(train, period["datetime"].min(), ltr).items():
        df = features(part, fold_period, f"内部{k}")
        if k == 1:
            holdout = df
        df = df[df.groupby("sid")["label"].transform("any")]
        df = df[df["label"] | (rng.random(len(df)) < ltr["negative_rate"])]
        train_folds[k] = df.assign(sid=df["sid"] + k * 1_000_000)
    evaluated = features(train, period, "評価期間")
    feature_seconds = time.perf_counter() - start
    feats = [c for c in evaluated.columns if c not in NOT_FEATURES]

    start = time.perf_counter()
    rest = pd.concat([df for k, df in train_folds.items() if k != 1])
    everything = pd.concat(train_folds.values())
    # 設定ごと・種ごとの内部分割 1 と評価期間の点数
    inner_scores, scores = {}, {}
    for i, grid in enumerate(ltr["grid"], 1):
        for seed in ltr["seeds"]:
            params = {**ltr["params"], **grid, "seed": seed}
            model = lgb.train(
                params,
                to_dataset(rest, feats),
                ltr["max_rounds"],
                valid_sets=[to_dataset(train_folds[1], feats)],
                callbacks=[lgb.early_stopping(ltr["early_stopping_rounds"], verbose=False)],
            )
            inner_scores[(i, seed)] = model.predict(
                holdout[feats], num_iteration=model.best_iteration
            )
            rounds = int(model.best_iteration * ltr["final_rounds_ratio"]) + 1
            full = lgb.train(params, to_dataset(everything, feats), rounds)
            scores[(i, seed)] = full.predict(evaluated[feats])
            print(f"設定 {i}・種 {seed}: 学習の回数 {rounds}", flush=True)
    train_seconds = time.perf_counter() - start

    # 全部の平均を「LTR」、設定ごとの種の平均と種 1 つのモデルを参考にする
    groups = {"LTR": list(scores)}
    for i in range(1, len(ltr["grid"]) + 1):
        groups[f"LTR（設定 {i}）"] = [key for key in scores if key[0] == i]
        groups[f"LTR（設定 {i}・種 {ltr['seeds'][0]}）"] = [(i, ltr["seeds"][0])]
    summaries = {}
    for name, keys in groups.items():
        inner = hit10_macro(holdout, average_rank(holdout, [inner_scores[k] for k in keys]))
        score = average_rank(evaluated, [scores[k] for k in keys])
        summaries[name] = {
            "内部分割 1 の Hit@10（マクロ）": inner,
            "モデルの数": len(keys),
            **summarize(ranks(evaluated, score)),
        }
    timings = pd.DataFrame(
        {
            "LTR": {
                "候補と特徴の作成（秒）": round(feature_seconds, 2),
                "順位付けの学習と予測（秒）": round(train_seconds, 2),
            }
        }
    )
    return pd.DataFrame(summaries), timings


if __name__ == "__main__":
    import argparse

    from src.config import load_config
    from src.experiment import save_run, set_seed

    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/evaluation.yaml")
    config = load_config(parser.parse_args().config)
    set_seed(config["seed"])
    results, timings = run(config)
    print(pd.concat([results, timings]).to_string())
    models = {name: "LightGBM lambdarank" for name in results.columns}
    run_dir = save_run(
        "ltr", "src.evaluation.ltr", config, data_files(config), models, results, timings
    )
    print(f"{run_dir} に保存しました")
