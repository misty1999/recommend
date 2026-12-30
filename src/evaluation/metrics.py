"""推薦リストの評価指標。正解は 1 件（次に訪れた地点）とする。"""

import math


def hit_rate(rank: int | None, k: int) -> float:
    """正解が上位 k 件に入っていれば 1。rank は正解の順位（1 から。リストにない場合は None）。"""
    return 1.0 if rank is not None and rank <= k else 0.0


def reciprocal_rank(rank: int | None) -> float:
    """正解の順位の逆数。リストにない場合は 0（リストの長さまでの MRR になる）。"""
    return 1.0 / rank if rank is not None else 0.0


def ndcg(rank: int | None, k: int) -> float:
    """正解が 1 件の場合の NDCG@k。理想の DCG は 1（正解が 1 位）。"""
    return 1.0 / math.log2(rank + 1) if rank is not None and rank <= k else 0.0


def category_entropy(categories: list[str]) -> float:
    """推薦リストのカテゴリの分布のエントロピー（自然対数）。すべて同じなら 0。"""
    n = len(categories)
    counts = [categories.count(c) for c in set(categories)]
    return -sum(c / n * math.log(c / n) for c in counts)
