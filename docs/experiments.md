# 実験の設定・乱数シード・結果の保存

更新日：2026-12-31

実験を再現できるように、設定の置き方、乱数シード、実行の記録の残し方を決める（#24）。

## 設定ファイルの構成

設定は `configs/` に処理ごとの YAML で置き、`src.config.load_config` で読み込む。

| ファイル | 処理 | 追加する Issue |
| --- | --- | --- |
| `preprocess.yaml` | 前処理（`src/data/preprocess.py`） | #19 |
| `split.yaml` | 時系列分割（`src/data/split.py`） | #22 |
| `evaluation.yaml` | 実データでの評価とベースライン（`src/evaluation/evaluate.py`） | #23 |
| モデルごとの学習の設定（例：`geomf.yaml`） | GeoMF・Flashback・強化学習 | #25・#26・#29 |
| 環境の設定（例：`simulator.yaml`） | 確率的ユーザー環境 | #27 |

まだ無いファイルは、そのモデルや環境を作る Issue で追加する。

## 乱数シード

- 設定ファイルに `seed` を書き、実行の最初に `src.experiment.set_seed(seed)` で Python・NumPy・PyTorch の乱数を固定する
- 環境（Gymnasium）は `env.reset(seed=...)` でシードを渡す（#27）
- 結果のばらつきを示す場合は、シードだけを変えた複数回の実行を記録する

## 実行の記録

評価などの実行のたびに、`experiments/runs/<日時>-<名前>/` に次のファイルを保存する。小さなテキストファイルなので Git で管理する（モデルの重みや大きな出力は `experiments/**/outputs/` に置き、Git 管理外）。

| ファイル | 内容 |
| --- | --- |
| `config.yaml` | 実行に使った設定。そのまま再実行できる |
| `meta.json` | 実行したモジュール、シード、Git のコミットと未コミットの変更の有無、使ったデータの SHA256、モデル（名前とクラス） |
| `results.csv` | 評価結果 |
| `timings.csv` | 学習・推論の時間。実行ごとに変わるため、再現の確認には使わない |

結果を文書や PR に載せるときは、実行の記録のディレクトリを示す。記録として残すのは、コードをコミットした後（`meta.json` の `dirty` が `false`）の実行にする。

```sh
uv run python -m src.evaluation.evaluate                     # 評価して記録を保存（configs/evaluation.yaml）
uv run python -m src.evaluation.evaluate --config <設定>      # 別の設定で評価
uv run python -m src.experiment reproduce experiments/runs/<日時>-<名前>  # 記録した設定で再実行し、結果が一致するか確認
```

`reproduce` は、記録したコミットやデータのハッシュが今と違う場合に注意を表示してから再実行し、`results.csv` と完全に一致するかを確かめる。

## 未確定のパラメータを変えるときの決まり

- 値は設定ファイルに書き、コードに埋め込まない
- 値を決めた・変えたときは、設定ファイルのコメントに根拠（比べた候補、選んだ基準、根拠となる実行の記録・文書・Issue）を書く
- 変えた理由は PR の本文にも書く。前の値で出した結果を文書に残す場合は、その結果がどの設定によるものか分かるようにする
- 候補の比較や選択には検証データを使い、テストデータは最終評価（#30）で 1 回だけ使う

## 実験管理ツール

MLflow などは、今は入れない。比べるのはモデル 5 種類程度で、上の実行の記録（設定・コミット・データのハッシュ・結果）で再現と比較に足りるため。パラメータの探索が増えて記録を一覧・比較しにくくなったら、改めて検討する。
