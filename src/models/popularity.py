"""人気度のベースライン。"""

import pandas as pd

from src.recommendation.base import Recommendation, State, top_k


class PopularityRecommender:
    """訓練データのチェックイン数が多い地点を、全ユーザーに同じ順で推薦する。"""

    def fit(self, train: pd.DataFrame, places: pd.DataFrame) -> None:
        self.places = places.set_index("placeid")
        self.popularity = train["placeid"].value_counts(normalize=True)
        self.ranking = top_k(self.popularity, self.places, len(self.popularity))

    def recommend(self, state: State, k: int) -> list[Recommendation]:
        return self.ranking[:k]


class CategoryPopularityRecommender:
    """ユーザーのカテゴリ嗜好 × 地点の人気度で推薦する（GeoSoCa の地理・社会の項を除いたもの）。

    嗜好は訓練データでのユーザーのカテゴリの割合を、全体の割合に向けて縮めたもの:
    (ユーザーのカテゴリ c の件数 + shrinkage × 全体での c の割合) / (ユーザーの件数 + shrinkage)。
    訓練データにいないユーザーは嗜好に全体の割合を使う（全体の割合 × 人気度。
    よく訪れられるカテゴリの地点が上がるため、人気度ベースラインとは順が変わることがある）。
    """

    def __init__(self, category: str, shrinkage: float):
        self.category = category
        self.shrinkage = shrinkage

    def fit(self, train: pd.DataFrame, places: pd.DataFrame) -> None:
        self.places = places.set_index("placeid")
        self.popularity = train["placeid"].value_counts(normalize=True)
        place_category = self.places.loc[self.popularity.index, self.category]
        categories = train["placeid"].map(self.places[self.category])
        counts = pd.crosstab(train["userid"], categories)
        self.overall = categories.value_counts(normalize=True).reindex(counts.columns)
        prefs = (counts + self.shrinkage * self.overall) / (
            counts.sum(axis=1).to_numpy()[:, None] + self.shrinkage
        )
        # 地点ごとの列に並べ替えておく（ユーザー × 候補地点）
        self.user_scores = (
            prefs[place_category.to_numpy()].set_axis(self.popularity.index, axis=1)
            * self.popularity.to_numpy()
        )
        self.default_scores = (
            self.overall[place_category.to_numpy()].set_axis(self.popularity.index)
            * self.popularity
        )

    def recommend(self, state: State, k: int) -> list[Recommendation]:
        if state.userid in self.user_scores.index:
            scores = self.user_scores.loc[state.userid]
        else:
            scores = self.default_scores
        return top_k(scores, self.places, k)
