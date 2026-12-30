"""GeoMF（Lian et al., KDD 2014）: 地理的な影響範囲を取り込んだ重み付き行列分解。

予測スコア: r_uv = p_u・q_v + x_u・y_v
- p_u, q_v: ユーザー・地点の潜在ベクトル
- y_v: 地点の影響範囲。グリッドのセル中心までの距離のガウス核（固定）
- x_u: ユーザーの活動範囲。非負でまばら（L1 正則化）

目的関数（原論文と同じ）:
  Σ_uv w_uv (c_uv - r_uv)^2 + γ (|P|^2 + |Q|^2) + λ |X|_1,  X >= 0
- c_uv: 訓練データで訪問したかどうか（0/1）。訪問していない組も 0 として全て使う
- w_uv = 1 + α log(1 + 訪問回数 / ε)。訪問していない組は 1

学習は原論文と同じく、P・Q を重み付き ALS で、X を射影勾配法で交互に更新する。
X の更新の歩幅はバックトラッキングで決める（原論文と違う点）。

カテゴリあり（use_category）: y_v の後ろにカテゴリの one-hot を加え、ユーザーごとの非負の重みを
地理と同じ方法で学習する（地点の特徴としてカテゴリを入れる LightFM 型の簡略版。原論文にはない）。

出力は相対的な嗜好・地理適合スコアであり、訪問確率や因果的な満足度ではない。
"""

import numpy as np
import pandas as pd
import scipy.sparse as sp

from src.recommendation.base import Recommendation, State, top_k

KM_PER_DEGREE = 111.0
# 経度 1 度の距離は対象都市圏の中心付近の緯度で近似する
REFERENCE_LATITUDE = 40.7


def influence_matrix(lat: np.ndarray, lng: np.ndarray, cell_km: float, sigma_km: float):
    """地点 × セルの影響範囲（疎行列）と、使うセルの数を返す。

    セルは cell_km 四方のグリッド。地点から 3σ 以内のセルだけを持つ。
    値は原論文と同じく (1/σ) K(d/σ)、K は標準正規分布の密度。
    """
    y = lat * KM_PER_DEGREE
    x = lng * KM_PER_DEGREE * np.cos(np.radians(REFERENCE_LATITUDE))
    radius = 3 * sigma_km
    rows, cells, values = [], [], []
    for i, (xi, yi) in enumerate(zip(x, y, strict=True)):
        cx = np.arange(np.floor((xi - radius) / cell_km), np.floor((xi + radius) / cell_km) + 1)
        cy = np.arange(np.floor((yi - radius) / cell_km), np.floor((yi + radius) / cell_km) + 1)
        gx, gy = np.meshgrid(cx, cy)
        d = np.hypot((gx + 0.5) * cell_km - xi, (gy + 0.5) * cell_km - yi)
        near = d <= radius
        rows.append(np.full(near.sum(), i))
        cells.append(gx[near].astype(np.int64) * 1_000_003 + gy[near].astype(np.int64))
        values.append(np.exp(-0.5 * (d[near] / sigma_km) ** 2) / np.sqrt(2 * np.pi) / sigma_km)
    cell_codes, cell_index = np.unique(np.concatenate(cells), return_inverse=True)
    matrix = sp.csr_matrix(
        (np.concatenate(values), (np.concatenate(rows), cell_index)),
        shape=(len(lat), len(cell_codes)),
        dtype=np.float32,
    )
    return matrix, len(cell_codes)


class GeoMFRecommender:
    def __init__(self, params: dict, seed: int):
        self.params = params
        self.seed = seed

    def fit(self, train: pd.DataFrame, places: pd.DataFrame) -> None:
        params = self.params
        self.places = places.set_index("placeid")
        self.users = pd.Index(sorted(train["userid"].unique()))
        self.items = pd.Index(sorted(train["placeid"].unique()))
        item_places = self.places.loc[self.items]

        counts = sp.csr_matrix(
            (
                np.ones(len(train), dtype=np.float32),
                (self.users.get_indexer(train["userid"]), self.items.get_indexer(train["placeid"])),
            ),
            shape=(len(self.users), len(self.items)),
        )
        counts.sum_duplicates()
        visited = counts.copy()
        visited.data[:] = 1
        # 重みのうち 1 を超える分（訪問した組だけ）
        extra = counts.copy()
        extra.data = params["alpha"] * np.log1p(counts.data / params["epsilon"])

        features, n_geo = influence_matrix(
            item_places["lat"].to_numpy(),
            item_places["lng"].to_numpy(),
            params["cell_km"],
            params["sigma_km"],
        )
        # 特徴ごとの L1 の強さ（地理とカテゴリで別に決められる）
        l1 = np.full(n_geo, params["l1"], dtype=np.float32)
        if params["use_category"]:
            codes, _ = pd.factorize(item_places["category"])
            one_hot = sp.csr_matrix(
                (np.ones(len(codes), dtype=np.float32), (np.arange(len(codes)), codes)),
                shape=(len(codes), codes.max() + 1),
            )
            features = sp.hstack([features, one_hot], format="csr")
            l1 = np.concatenate([l1, np.full(one_hot.shape[1], params["category_l1"], np.float32)])

        rng = np.random.default_rng(self.seed)
        dim = params["dim"]
        self.P = rng.normal(0, 0.01, (len(self.users), dim)).astype(np.float32)
        self.Q = rng.normal(0, 0.01, (len(self.items), dim)).astype(np.float32)
        self.X = np.zeros((len(self.users), features.shape[1]), dtype=np.float32)
        self.features = features

        dense_visited = visited.toarray()
        step = 1.0
        for _ in range(params["iterations"]):
            offset = self._offset()
            self.P = self._als(dense_visited - offset, extra, self.Q)
            self.Q = self._als((dense_visited - offset).T, extra.T.tocsr(), self.P)
            for _ in range(params["x_steps"]):
                step = self._update_x(dense_visited, extra, l1, step)

        self.popularity = train["placeid"].value_counts(normalize=True)
        self.cache = {}

    def _offset(self) -> np.ndarray:
        """X Y^T（ユーザー × 地点）。"""
        return (self.features @ self.X.T).T

    def _als(self, target: np.ndarray, extra: sp.csr_matrix, fixed: np.ndarray) -> np.ndarray:
        """重み付き最小二乗で、target ≈ (求める行列) fixed^T を行ごとに解く。

        重みは 1 + extra。target は 0/1 から X Y^T を引いたもの。
        """
        gamma = self.params["gamma"]
        base = fixed.T @ fixed + gamma * np.eye(fixed.shape[1], dtype=np.float32)
        # Σ_v w_uv target_uv fixed_v = target @ fixed + Σ_{訪問した v} extra_uv target_uv fixed_v
        rhs = target @ fixed + extra.multiply(target).tocsr() @ fixed
        result = np.empty((target.shape[0], fixed.shape[1]), dtype=np.float32)
        for row in range(target.shape[0]):
            start, end = extra.indptr[row], extra.indptr[row + 1]
            cols = extra.indices[start:end]
            weighted = fixed[cols] * extra.data[start:end, None]
            result[row] = np.linalg.solve(base + fixed[cols].T @ weighted, rhs[row])
        return result

    def _objective(self, residual: np.ndarray, extra: sp.coo_matrix, l1: np.ndarray) -> float:
        observed = residual[extra.row, extra.col]
        loss = float((residual**2).sum()) + float((extra.data * observed**2).sum())
        return loss + float((self.X * l1).sum())

    def _update_x(
        self, visited: np.ndarray, extra: sp.csr_matrix, l1: np.ndarray, step: float
    ) -> float:
        """X を射影勾配法で 1 回更新し、次に試す歩幅を返す。

        目的関数が下がるまで歩幅を半分にし、下がった歩幅を次の更新でも使う。
        """
        extra = extra.tocoo()
        base = self.P @ self.Q.T - visited
        residual = base + self._offset()
        current = self._objective(residual, extra, l1)
        # 重み付きの残差 w_uv * residual_uv（重みが 1 を超えるのは訪問した組だけ）
        weighted = residual
        weighted[extra.row, extra.col] += extra.data * residual[extra.row, extra.col]
        gradient = 2 * (self.features.T @ weighted.T).T + l1
        X = self.X
        for _ in range(30):
            candidate = np.maximum(X - step * gradient, 0).astype(np.float32)
            self.X = candidate
            if self._objective(base + self._offset(), extra, l1) <= current:
                return step
            step /= 2
        self.X = X
        return step

    def scores(self, userid: int) -> pd.Series:
        """候補地点（訓練データの地点）ごとのスコア。"""
        row = self.users.get_loc(userid)
        values = self.Q @ self.P[row] + self.features @ self.X[row]
        return pd.Series(values, index=self.items)

    def recommend(self, state: State, k: int) -> list[Recommendation]:
        # 訓練データにいないユーザーは、人気度の順で推薦する
        if state.userid not in self.users:
            return top_k(self.popularity, self.places, k)
        # 学習後は履歴で変わらないので、ユーザーごとに使い回す
        key = (state.userid, k)
        if key not in self.cache:
            self.cache[key] = top_k(self.scores(state.userid), self.places, k)
        return self.cache[key]
