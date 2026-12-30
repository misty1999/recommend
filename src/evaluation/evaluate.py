"""実データでの評価（逐次評価）。

使い方: uv run python -m src.evaluation.evaluate [--config configs/evaluation.yaml]
実行のたびに、設定・結果などを experiments/runs/ に保存する（src/experiment.py）
- 評価する行は、評価期間（検証またはテスト）のうちユーザーと地点の両方が訓練データにある行（known）
- 各行の状態の履歴は、そのユーザーの訓練データの行と評価期間の行のうち、予測時刻より厳密に前の行。
  評価期間の行は、正解を予測した後に観測として履歴に加える（逐次評価）。
  履歴に入れるのは候補集合（訓練データの地点）にある地点だけ
- 指標はユーザーごとに平均してからユーザー間で平均する（マクロ平均）。
  比較のため行の単純平均（マイクロ平均）も出す
- 訪問済み除外: 正解が新規の地点の行だけを、履歴にある地点を候補から外して評価する
"""

import time
from pathlib import Path

import pandas as pd

from src.evaluation.metrics import category_entropy, hit_rate, ndcg, reciprocal_rank
from src.models.geomf.model import GeoMFRecommender
from src.models.popularity import CategoryPopularityRecommender, PopularityRecommender
from src.recommendation.base import Recommender, State

KS = [5, 10]


def make_states(train: pd.DataFrame, period: pd.DataFrame) -> list[tuple[State, int]]:
    """評価する行ごとに (状態, 正解の地点) を作る。period は評価期間の全行（known 列つき）。"""
    candidates = set(train["placeid"])
    observed = pd.concat([train, period[period["placeid"].isin(candidates)]])
    observed = observed[["userid", "placeid", "datetime"]].sort_values(
        ["userid", "datetime"], kind="stable"
    )
    histories = dict(list(observed.groupby("userid")))
    states = []
    for row in period[period["known"]].itertuples():
        history = histories[row.userid]
        end = history["datetime"].searchsorted(row.datetime, side="left")
        state = State(
            userid=row.userid,
            datetime=row.datetime,
            history=history.iloc[:end][["placeid", "datetime"]].reset_index(drop=True),
        )
        states.append((state, row.placeid))
    return states


def evaluate(
    model: Recommender,
    states: list[tuple[State, int]],
    places: pd.DataFrame,
    k: int,
    exclude_visited: bool = False,
) -> tuple[pd.DataFrame, float]:
    """行ごとの結果と、1 行あたりの推論時間（ミリ秒）を返す。

    exclude_visited: 履歴にある地点を除いた上位 k 件で評価する
    """
    if k < max(KS):
        # k 件より下の順位が分からず、@10 などの指標が正しく計算できないため
        raise ValueError(f"k は {max(KS)} 以上にしてください: {k}")
    if not states:
        raise ValueError("評価する行（ユーザーと地点の両方が訓練データにある行）がありません")
    activity = places.set_index("placeid")["activity_type"]
    rows = []
    start = time.perf_counter()
    if exclude_visited:
        lists = []
        for state, _ in states:
            seen = set(state.history["placeid"])
            recs = [r for r in model.recommend(state, k + len(seen)) if r.placeid not in seen]
            lists.append(recs[:k])
    else:
        lists = [model.recommend(state, k) for state, _ in states]
    elapsed = time.perf_counter() - start
    for (state, target), recs in zip(states, lists, strict=True):
        ids = [r.placeid for r in recs]
        rank = ids.index(target) + 1 if target in ids else None
        types = [activity[i] for i in ids]
        row = {
            "userid": state.userid,
            "visited": bool(state.history["placeid"].eq(target).any()),
            "rank": rank,
            "mrr": reciprocal_rank(rank),
            "category_match": float(types[0] == activity[target]),
            "activity_types": len(set(types)),
            "category_entropy": category_entropy(types),
            "places": ids,
        }
        for n in KS:
            row[f"hit@{n}"] = hit_rate(rank, n)
            row[f"ndcg@{n}"] = ndcg(rank, n)
        rows.append(row)
    return pd.DataFrame(rows), elapsed / len(states) * 1000


METRICS = [
    *[f"{m}@{n}" for m in ["hit", "ndcg"] for n in KS],
    "mrr",
    "category_match",
    "activity_types",
    "category_entropy",
]


def summarize(result: pd.DataFrame, n_candidates: int) -> dict:
    """全体・既訪問・新規の正解ごとに、マクロ平均とマイクロ平均を集計する。"""
    summary = {
        "評価ユーザー": result["userid"].nunique(),
        "予測件数": len(result),
        "既訪問の正解の割合": round(result["visited"].mean(), 3),
        "候補カバレッジ": round(result["places"].explode().nunique() / n_candidates, 4),
    }
    for label, part in [
        ("全体", result),
        ("既訪問", result[result["visited"]]),
        ("新規", result[~result["visited"]]),
    ]:
        macro = part.groupby("userid")[METRICS].mean().mean()
        micro = part[METRICS].mean()
        for m in METRICS:
            summary[f"{label}・{m}（マクロ）"] = round(macro[m], 4)
            summary[f"{label}・{m}（マイクロ）"] = round(micro[m], 4)
    return summary


def build_models(config: dict) -> dict[str, Recommender]:
    category = config["category_popularity"]
    geomf = config["geomf"]
    return {
        "人気度": PopularityRecommender(),
        "カテゴリ人気度": CategoryPopularityRecommender(
            category["category"], category["shrinkage"]
        ),
        "GeoMF": GeoMFRecommender({**geomf, "use_category": False}, config["seed"]),
        "GeoMF（カテゴリあり）": GeoMFRecommender({**geomf, "use_category": True}, config["seed"]),
    }


def data_files(config: dict) -> list[Path]:
    split_dir = Path(config["split_dir"])
    return [
        Path(config["processed_dir"]) / "places.csv",
        split_dir / "train.csv",
        split_dir / config["eval_file"],
    ]


def run(config: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """評価結果と、学習・推論の時間（実行ごとに変わる）を返す。"""
    places_path, train_path, period_path = data_files(config)
    places = pd.read_csv(places_path)
    train = pd.read_csv(train_path, parse_dates=["datetime"])
    period = pd.read_csv(period_path, parse_dates=["datetime"])
    states = make_states(train, period)
    new_states = [(s, target) for s, target in states if not s.history["placeid"].eq(target).any()]

    summaries = {}
    timings = {}
    for name, model in build_models(config).items():
        start = time.perf_counter()
        model.fit(train, places)
        fit_seconds = time.perf_counter() - start
        result, ms_per_row = evaluate(model, states, places, config["k"])
        summaries[name] = summarize(result, train["placeid"].nunique())
        excluded, _ = evaluate(model, new_states, places, config["k"], exclude_visited=True)
        for key, value in summarize(excluded, train["placeid"].nunique()).items():
            if key.startswith("全体・") or key == "候補カバレッジ":
                summaries[name][f"訪問済み除外・{key.removeprefix('全体・')}"] = value
        timings[name] = {
            "学習時間（秒）": round(fit_seconds, 2),
            "推論時間（ミリ秒/件）": round(ms_per_row, 3),
        }
    return pd.DataFrame(summaries), pd.DataFrame(timings)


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
    models = {name: type(model).__name__ for name, model in build_models(config).items()}
    run_dir = save_run(
        "evaluate", "src.evaluation.evaluate", config, data_files(config), models, results, timings
    )
    print(f"{run_dir} に保存しました")
