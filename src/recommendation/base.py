"""全モデルで共通の推薦インターフェース。

状態 s_t = (u, H_{u,t}, p_t, t) を State で表す。
各モデルは候補集合の地点にスコアを付けて上位 k 件を返す。
モデル固有のスコアはモデルの中での順位付けにだけ使い、モデル間で大小を比べない。
"""

from dataclasses import dataclass
from typing import Protocol

import pandas as pd


@dataclass(frozen=True)
class State:
    """予測時点の状態。

    history は、そのユーザーの予測時刻より厳密に前のチェックイン（placeid, datetime。時刻順）。
    最新の観測地点 p_t は history の最後の行。
    """

    userid: int
    datetime: pd.Timestamp
    history: pd.DataFrame


@dataclass(frozen=True)
class Recommendation:
    placeid: int
    lat: float
    lng: float
    rank: int
    score: float


class Recommender(Protocol):
    def fit(self, train: pd.DataFrame, places: pd.DataFrame) -> None:
        """訓練データ（userid, placeid, datetime）と地点表で学習する。

        候補集合は訓練データの地点。
        """

    def recommend(self, state: State, k: int) -> list[Recommendation]:
        """候補集合からスコアの高い順に k 件を返す（rank は 1 から）。"""


def top_k(scores: pd.Series, places: pd.DataFrame, k: int) -> list[Recommendation]:
    """地点 ID を索引とするスコアから上位 k 件を作る。同じスコアは地点 ID の小さい順。

    places は placeid を索引とし、lat, lng 列を持つ。
    """
    order = scores.sort_index(kind="stable").sort_values(ascending=False, kind="stable")[:k]
    return [
        Recommendation(
            placeid=int(placeid),
            lat=float(places.at[placeid, "lat"]),
            lng=float(places.at[placeid, "lng"]),
            rank=rank,
            score=float(score),
        )
        for rank, (placeid, score) in enumerate(order.items(), start=1)
    ]
