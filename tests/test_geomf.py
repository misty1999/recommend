import numpy as np
import pandas as pd
import pytest

from src.models.geomf.model import GeoMFRecommender, influence_matrix
from src.recommendation.base import State

PARAMS = {
    "dim": 4,
    "gamma": 0.1,
    "alpha": 10.0,
    "epsilon": 1.0,
    "l1": 0.01,
    "category_l1": 0.01,
    "cell_km": 1.0,
    "sigma_km": 1.0,
    "iterations": 5,
    "x_steps": 1,
    "use_category": False,
}

# 西の地区（地点 1〜3）と、約 50 km 東の地区（地点 4〜6）
PLACES = pd.DataFrame(
    {
        "placeid": [1, 2, 3, 4, 5, 6],
        "lat": [40.70, 40.71, 40.72, 40.70, 40.71, 40.72],
        "lng": [-74.00, -74.01, -74.00, -73.40, -73.41, -73.40],
        "category": ["Cafe", "Bar", "Cafe", "Cafe", "Bar", "Cafe"],
    }
)


def checkins(pairs):
    rows = [
        [u, p, pd.Timestamp("2010-01-01") + pd.Timedelta(hours=i)] for i, (u, p) in enumerate(pairs)
    ]
    return pd.DataFrame(rows, columns=["userid", "placeid", "datetime"])


def state(userid):
    return State(userid=userid, datetime=pd.Timestamp("2010-02-01"), history=checkins([]))


def test_influence_matrix_is_local_and_positive():
    lat = np.array([40.70, 40.70])
    lng = np.array([-74.00, -73.40])

    matrix, n_cells = influence_matrix(lat, lng, cell_km=1.0, sigma_km=1.0)

    assert matrix.shape == (2, n_cells)
    # 約 50 km 離れた 2 地点は、3σ 以内のセルを共有しない
    assert matrix[0].multiply(matrix[1]).nnz == 0
    # 値は正で、σ = 1 km の核の最大値 1/√(2π) 以下
    assert matrix.max() <= 1 / np.sqrt(2 * np.pi)
    assert (matrix.data > 0).all()


def test_geomf_prefers_unvisited_place_near_user_activity():
    # ユーザー 1 は西の地区、ユーザー 2 は東の地区で活動する。ユーザー 3・4 は両方に行く
    train = checkins(
        [(1, 1), (1, 2), (1, 1), (2, 4), (2, 5), (2, 4)]
        + [(3, 1), (3, 3), (3, 4), (3, 6), (4, 2), (4, 3), (4, 5), (4, 6)]
    )
    model = GeoMFRecommender(PARAMS, seed=0)
    model.fit(train, PLACES)

    # 未訪問の地点のうち、ユーザー 1 には西の地点 3、ユーザー 2 には東の地点 6 を上にする
    scores_1 = model.scores(1)
    scores_2 = model.scores(2)
    assert scores_1[3] > scores_1[6]
    assert scores_2[6] > scores_2[3]
    # 活動範囲 X は非負
    assert (model.X >= 0).all()


def test_geomf_recommend_returns_candidates_and_is_reproducible():
    train = checkins([(1, 1), (1, 2), (2, 2), (2, 4), (3, 5), (3, 1)])
    first = GeoMFRecommender(PARAMS, seed=0)
    first.fit(train, PLACES)
    second = GeoMFRecommender(PARAMS, seed=0)
    second.fit(train, PLACES)

    recs = first.recommend(state(1), 3)

    assert [r.rank for r in recs] == [1, 2, 3]
    # 訓練データにない地点 3・6 は候補に入らない
    assert {r.placeid for r in first.recommend(state(1), 10)} == {1, 2, 4, 5}
    assert [r.placeid for r in recs] == [r.placeid for r in second.recommend(state(1), 3)]
    # 訓練データにいないユーザーには人気度の順で推薦する
    assert first.recommend(state(99), 1)[0].placeid in {1, 2}


@pytest.mark.parametrize("use_category", [False, True])
def test_geomf_category_switch_changes_features(use_category):
    train = checkins([(1, 1), (1, 2), (2, 4), (2, 5)])
    model = GeoMFRecommender({**PARAMS, "use_category": use_category}, seed=0)
    model.fit(train, PLACES)

    _, n_cells = influence_matrix(
        PLACES.set_index("placeid").loc[[1, 2, 4, 5], "lat"].to_numpy(),
        PLACES.set_index("placeid").loc[[1, 2, 4, 5], "lng"].to_numpy(),
        1.0,
        1.0,
    )
    # カテゴリありでは、カテゴリの数（Cafe・Bar の 2）だけ特徴の列が増える
    assert model.features.shape[1] == n_cells + (2 if use_category else 0)
