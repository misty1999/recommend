import math

import pandas as pd
import pytest

from src.evaluation.evaluate import evaluate, make_states, summarize
from src.evaluation.metrics import category_entropy, hit_rate, ndcg, reciprocal_rank
from src.models.popularity import CategoryPopularityRecommender, PopularityRecommender
from src.recommendation.base import State, top_k

PLACES = pd.DataFrame(
    {
        "placeid": [10, 20, 30],
        "lat": [40.1, 40.2, 40.3],
        "lng": [-74.1, -74.2, -74.3],
        "activity_type": ["Food", "Food", "Outdoors"],
    }
)


def checkins(rows, known=None):
    df = pd.DataFrame(rows, columns=["userid", "placeid", "datetime"])
    df = df.assign(datetime=pd.to_datetime(df["datetime"]))
    if known is not None:
        df = df.assign(known=known)
    return df


def test_metrics():
    assert hit_rate(3, 5) == 1.0
    assert hit_rate(6, 5) == 0.0
    assert hit_rate(None, 5) == 0.0
    assert reciprocal_rank(4) == 0.25
    assert reciprocal_rank(None) == 0.0
    assert ndcg(1, 5) == 1.0
    assert ndcg(3, 5) == pytest.approx(0.5)
    assert ndcg(6, 5) == 0.0
    assert category_entropy(["Food", "Food"]) == 0.0
    assert category_entropy(["Food", "Outdoors"]) == pytest.approx(math.log(2))


def test_top_k_breaks_ties_by_placeid():
    scores = pd.Series({30: 0.5, 20: 0.5, 10: 0.1})

    recs = top_k(scores, PLACES.set_index("placeid"), 2)

    assert [(r.placeid, r.rank) for r in recs] == [(20, 1), (30, 2)]
    assert (recs[0].lat, recs[0].lng) == (40.2, -74.2)


def test_popularity_recommends_by_training_counts():
    train = checkins([[1, 30, "2010-01-01"], [2, 30, "2010-01-02"], [1, 10, "2010-01-03"]])
    model = PopularityRecommender()
    model.fit(train, PLACES)

    states = make_states(train, checkins([[1, 10, "2010-02-01"]], known=[True]))
    recs = model.recommend(states[0][0], 5)

    # 訓練データにない地点 20 は候補に入らない
    assert [r.placeid for r in recs] == [30, 10]


def test_category_popularity_uses_user_preference():
    train = checkins(
        [
            [1, 30, "2010-01-01"],
            [2, 30, "2010-01-02"],
            [3, 30, "2010-01-03"],
            [1, 10, "2010-01-04"],
            [4, 10, "2010-01-05"],
            [4, 10, "2010-01-06"],
            [4, 10, "2010-01-07"],
        ]
    )
    model = CategoryPopularityRecommender("activity_type", shrinkage=0)
    model.fit(train, PLACES)

    period = checkins([[4, 30, "2010-02-01"], [5, 30, "2010-02-01"]], known=[True, False])
    state = make_states(train, period)[0][0]

    # ユーザー 4 は Food だけを訪れているので、人気度の高い Outdoors の地点 30 より 10 が上
    assert [r.placeid for r in model.recommend(state, 2)] == [10, 30]


def test_make_states_uses_only_strictly_earlier_checkins():
    train = checkins([[1, 10, "2010-01-01"], [2, 20, "2010-01-01"]])
    period = checkins(
        [
            [1, 30, "2010-02-01 10:00"],
            [1, 20, "2010-02-01 12:00"],
            [1, 10, "2010-02-01 12:00"],
            [1, 20, "2010-02-01 13:00"],
        ],
        known=[False, True, True, True],
    )

    states = make_states(train, period)

    # 1 行目は known でないので評価しない。地点 30 は候補にないので履歴にも入らない
    assert [target for _, target in states] == [20, 10, 20]
    histories = [s.history["placeid"].tolist() for s, _ in states]
    # 同じ時刻の行（12:00 の 2 行）は互いの履歴に入らない
    assert histories == [[10], [10], [10, 20, 10]]
    for state, _ in states:
        assert (state.history["datetime"] < state.datetime).all()


def test_summarize_macro_and_micro_averages():
    train = checkins([[1, 10, "2010-01-01"], [1, 10, "2010-01-02"], [2, 20, "2010-01-03"]])
    period = checkins(
        [
            [1, 10, "2010-02-01"],
            [1, 10, "2010-02-02"],
            [1, 10, "2010-02-03"],
            [2, 20, "2010-02-01"],
        ],
        known=[True] * 4,
    )
    model = PopularityRecommender()
    model.fit(train, PLACES)

    result, _ = evaluate(model, make_states(train, period), PLACES, k=10)
    summary = summarize(result, n_candidates=4)

    # ユーザー 1 の正解（地点 10）は 3 件とも 1 位、ユーザー 2 の正解（地点 20）は 2 位
    assert summary["全体・mrr（マイクロ）"] == 0.875
    assert summary["全体・mrr（マクロ）"] == 0.75
    assert summary["既訪問の正解の割合"] == 1.0
    # 推薦に入った地点は 10・20 の 2 つ
    assert summary["候補カバレッジ"] == 0.5


def test_category_popularity_for_unseen_user_weights_category_share():
    # 地点 10（Outdoors 扱い）は 4 件で人気度は 1 位。Food の地点 20・30 は 3 件ずつだが、
    # Food 全体の割合が高いため、訓練データにいないユーザーには 20・30 が上になる
    places = PLACES.assign(activity_type=["Outdoors", "Food", "Food"])
    rows = [[1, 10, "2010-01-01"]] * 4 + [[1, 20, "2010-01-02"]] * 3 + [[1, 30, "2010-01-03"]] * 3
    train = checkins(rows)
    model = CategoryPopularityRecommender("activity_type", shrinkage=1)
    model.fit(train, places)

    state = State(userid=99, datetime=pd.Timestamp("2010-02-01"), history=train.iloc[:0])

    assert [r.placeid for r in model.recommend(state, 3)] == [20, 30, 10]


def test_evaluate_rejects_short_lists():
    train = checkins([[1, 10, "2010-01-01"]])
    model = PopularityRecommender()
    model.fit(train, PLACES)
    states = make_states(train, checkins([[1, 10, "2010-02-01"]], known=[True]))

    with pytest.raises(ValueError):
        evaluate(model, states, PLACES, k=5)


def test_evaluate_rejects_no_rows_to_evaluate():
    train = checkins([[1, 10, "2010-01-01"]])
    model = PopularityRecommender()
    model.fit(train, PLACES)
    states = make_states(train, checkins([[2, 10, "2010-02-01"]], known=[False]))

    with pytest.raises(ValueError):
        evaluate(model, states, PLACES, k=10)


def test_evaluate_excludes_visited_places():
    train = checkins([[1, 10, "2010-01-01"], [1, 10, "2010-01-02"], [2, 20, "2010-01-03"]])
    model = PopularityRecommender()
    model.fit(train, PLACES)
    states = make_states(train, checkins([[1, 20, "2010-02-01"]], known=[True]))

    result, _ = evaluate(model, states, PLACES, k=10, exclude_visited=True)

    # 人気度 1 位の地点 10 は訪問済みなので外れ、地点 20 が 1 位になる
    assert result["places"][0] == [20]
    assert result["rank"][0] == 1
