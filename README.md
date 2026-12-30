# recommend

実世界の訪問履歴に基づくユーザーモデリングと、多目的強化学習を用いた地点推薦の比較評価。

スコープとタスク一覧は [Epic #16](https://github.com/misty1999/recommend/issues/16) を参照。

## ディレクトリ構成

```
data/                # データ取得手順・処理済みデータ（生データは Git 管理外）
notebooks/           # EDA と結果の可視化
src/
  data/              # 前処理・分割・候補生成
  models/
    geomf/
    flashback/
    rl/
  simulator/         # 反応モデル・状態遷移・報酬
  evaluation/        # 実データとシミュレーション評価
  recommendation/    # 共通推薦インターフェース
  api/
configs/             # データ分割・学習・環境・評価の設定（YAML）
tests/
experiments/         # 設定・実験結果・モデル情報
docs/
frontend/
```

## セットアップ

[uv](https://docs.astral.sh/uv/) を使う。PyTorch は CPU 版を入れる。

```sh
uv sync
```

## よく使うコマンド

```sh
uv run pytest                  # テスト（実データが必要なテストも含む）
uv run pytest -m "not real_data"  # CI と同じテスト
uv run ruff check .            # lint
uv run ruff format .           # フォーマット
uv run jupyter lab             # Notebook
```

## 設定ファイル

設定は `configs/` に YAML で置き、`src.config.load_config` で読み込む。

```python
from src.config import load_config

config = load_config("configs/split.yaml")
```

## データ

地点カテゴリ付き Gowalla（ニューヨーク都市圏, 2009-03〜2011-07）を使う。生データはリポジトリに含めない。出典・利用条件・前処理の詳細は [docs/data.md](docs/data.md) を参照。

```sh
uv run python -m src.data.download    # 生データの取得（data/raw/gowalla_ny/）
uv run python -m src.data.preprocess  # 前処理（data/processed/gowalla_ny/）
uv run python -m src.data.split       # 時系列分割（data/processed/gowalla_ny/split/）
```

- Rui Zhao, Yong Gao. *Discovering activity transition patterns in social media check-in behavior via temporal activity motifs*. Scientific Reports 15, 29030 (2025). https://doi.org/10.1038/s41598-025-14843-x
- データ：Zhao, R., & Gao, Y. (2025). Gowalla check-in dataset (Version v1.0.0) [Dataset]. Zenodo. https://doi.org/10.5281/zenodo.15067024
- ライセンス：[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本リポジトリでは前処理・加工して使う

## 評価

全モデルは共通の推薦インターフェース（`src/recommendation/base.py`）で、同じ評価（`src/evaluation/evaluate.py`）にかける。評価の方法と結果は [docs/evaluation.md](docs/evaluation.md) を参照。

```sh
uv run python -m src.evaluation.evaluate  # ベースラインの評価（configs/evaluation.yaml。既定は検証データ）
uv run python -m src.experiment reproduce experiments/runs/<日時>-<名前>  # 記録した評価の再現
```

実行のたびに、設定・シード・Git のコミット・データのハッシュ・結果を `experiments/runs/` に保存する。詳細は [docs/experiments.md](docs/experiments.md) を参照。
