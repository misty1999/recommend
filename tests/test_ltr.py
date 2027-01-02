import numpy as np
import pandas as pd

from src.data.split import mark_known
from src.evaluation.ltr import average_rank, ranks, summarize
from src.models.ltr.features import build, companion_pairs

GEOMF = {
    "dim": 4,
    "gamma": 0.1,
    "alpha": 10.0,
    "epsilon": 1.0,
    "l1": 0.01,
    "category_l1": 0.01,
    "cell_km": 1.0,
    "sigma_km": 1.0,
    "iterations": 2,
    "x_steps": 1,
}


def test_companion_pairs_within_hours_in_both_directions():
    t0 = pd.Timestamp("2010-01-01")
    every = pd.DataFrame(
        {
            "userid": [1, 2, 3, 1],
            "placeid": [10, 10, 10, 20],
            "datetime": [t0, t0 + pd.Timedelta(minutes=30), t0 + pd.Timedelta(hours=3), t0],
        }
    )

    pairs = companion_pairs(every)

    # 1 時間以内なのはユーザー 1 と 2 だけ。組ができた時刻は後のチェックイン
    assert sorted(zip(pairs["u"], pairs["v"], strict=True)) == [(1, 2), (2, 1)]
    assert (pairs["t"] == t0 + pd.Timedelta(minutes=30)).all()


def test_build_excludes_visited_places_and_revisit_rows():
    # 近傍の計算（似たユーザー上位 200 人・1 歩目の上位 200 地点）に足りる数のユーザーと地点
    rng = np.random.default_rng(0)
    n_places, n_users = 250, 220
    places = pd.DataFrame(
        {
            "lat": 40.6 + rng.random(n_places) * 0.2,
            "lng": -74.1 + rng.random(n_places) * 0.2,
            "category": rng.choice(["Cafe", "Bar", "Park"], n_places),
        },
        index=pd.Index(np.arange(n_places), name="placeid"),
    )
    t0 = pd.Timestamp("2010-01-01")
    rows = [
        [u, int(rng.integers(n_places)), t0 + pd.Timedelta(hours=int(rng.integers(24 * 60)))]
        for u in range(n_users)
        for _ in range(8)
    ]
    data = pd.DataFrame(rows, columns=["userid", "placeid", "datetime"])
    train = data[data["datetime"] < t0 + pd.Timedelta(days=50)]
    period = mark_known(data[data["datetime"] >= t0 + pd.Timedelta(days=50)], train)

    df = build(train, period, places, GEOMF, 0, 5, "テスト")

    items = pd.Index(sorted(train["placeid"].unique()))
    observed = pd.concat([train, period[period["placeid"].isin(items)]])
    for sid, g in df.groupby("sid"):
        row = period[period["known"]].iloc[sid]
        mine = observed[observed["userid"] == row.userid]
        before = mine[mine["datetime"] < row.datetime]
        seen = set(items.get_indexer(before["placeid"]))
        # 正解が新規の行だけで、履歴にある地点は候補にない。正解は高々 1 件
        assert row.placeid not in set(before["placeid"])
        assert not seen & set(g["cand"])
        assert g["label"].sum() <= 1


def test_ranks_treat_missing_and_low_targets_as_misses():
    df = pd.DataFrame(
        {
            # 行 0: 正解が 2 位。行 1: 正解が候補にない。行 2: 正解が 11 位
            "sid": [0, 0, 1] + [2] * 11,
            "userid": [1, 1, 1] + [2] * 11,
            "label": [False, True, False] + [False] * 10 + [True],
        }
    )
    score = np.array([2.0, 1.0, 1.0] + list(range(11, 0, -1)), dtype=float)

    r = ranks(df, score)
    summary = summarize(r)

    assert list(r["rank"]) == [2, None, None]
    # ユーザー 1 は 2 行のうち 1 行、ユーザー 2 は 0 行が当たり
    assert summary["訪問済み除外・hit@10（マクロ）"] == 0.25
    assert summary["訪問済み除外・hit@10（マイクロ）"] == round(1 / 3, 4)


def test_average_rank_averages_percentiles_within_each_row():
    df = pd.DataFrame({"sid": [0, 0, 1, 1]})
    # 2 つのモデルの点数の大きさは違うが、行の中の順位の割合にしてから平均する
    scores = [np.array([1.0, 2.0, 5.0, 3.0]), np.array([200.0, 100.0, 0.5, 0.9])]

    avg = average_rank(df, scores)

    assert list(avg) == [0.75, 0.75, 0.75, 0.75]
