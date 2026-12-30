# データの出典と利用条件

更新日：2026-12-30

採用データは、地点カテゴリ付き Gowalla（ニューヨーク都市圏, Zhao & Gao 2025）。データ・論文とも CC BY 4.0 で、出典・ライセンス・加工した旨を表示すれば利用・加工できる。ただし、元の Gowalla サービスの規約や第三者の権利は確認できていない（「制約」を参照）。

## 採用データ

- 対象：New York-Newark-Jersey City, NY-NJ-PA 都市圏、2009-03〜2011-07
- 規模：788,575 チェックイン / 20,944 ユーザー / 50,790 地点（取得したファイルを直接集計）
- 列：`userid`（匿名化済み）, `placeid`, `datetime`（現地時間）, `lat`, `lng`, `spot_categories`
- 付属ファイル：`gowalla_category_structure.json`（Gowalla 公式の多階層分類）、`gowalla_categories_readjusted.json`（論文の手動調整版）

採用理由：

- 全チェックインに地点カテゴリが付いており、カテゴリを使ったユーザーモデリングができる
- 1都市圏・約 79 万件で、ローカル1台の計算環境で扱える規模
- 公開先とライセンス（CC BY 4.0）が明示されている

## 出典

| 種類 | 内容 |
| --- | --- |
| 論文 | Rui Zhao, Yong Gao. *Discovering activity transition patterns in social media check-in behavior via temporal activity motifs*. Scientific Reports 15, 29030 (2025). https://doi.org/10.1038/s41598-025-14843-x |
| データ（Zenodo） | Zhao, R., & Gao, Y. (2025). Gowalla check-in dataset (Version v1.0.0) [Dataset]. Zenodo. https://doi.org/10.5281/zenodo.15067024 |
| データ（GitHub） | https://github.com/piggyzxx/gowalla_check_in_dataset （commit `10d5ed50fc73c71524119cbd57812478da4ab236`） |

- Zenodo の DOI は2つある。`10.5281/zenodo.15067023` は全バージョン共通、`10.5281/zenodo.15067024` は v1.0.0 専用。再現性のため、本プロジェクトでは v1.0.0 専用の DOI を記載する
- 論文の Data availability には「The datasets generated and/or analyzed during the current study are available in the Zenodo repository, https://doi.org/10.5281/zenodo.15067023.」とあり、論文と Zenodo のデータが対応している
- Zenodo の zip に含まれるフォルダ名は `piggyzxx-gowalla_check_in_dataset-10d5ed5` で、GitHub の commit と一致する
- Zenodo と GitHub の README では論文名が「…in check-in data through temporal activity motifs」になっている。引用には論文の正式タイトルを使う

## 利用条件

| 対象 | ライセンス | 確認方法 |
| --- | --- | --- |
| データ（Zenodo v1.0.0） | CC BY 4.0（Creative Commons Attribution 4.0 International） | 2026-12-27 にレコードページを目視で確認（スクリーンショットは #18 のコメントに添付） |
| 論文 | CC BY 4.0 | Crossref のメタデータで確認 |
| データ（GitHub） | LICENSE ファイルなし。README にも利用条件の記載なし | リポジトリを確認 |

GitHub 版にはライセンスの記載がないため、ライセンスの根拠は Zenodo とする。

## クレジット表記の方針

README の「データ」の節に次を記載する（CC BY 4.0 の表示義務）。

- 論文と Zenodo（v1.0.0 専用 DOI）の出典
- ライセンスが CC BY 4.0 であることと、ライセンスへのリンク
- 本リポジトリで前処理・加工していること

## 利用方針

- 目的は非商用の個人学習・ポートフォリオ
- 生データはローカルで管理し、再配布しない
- モデルの学習・評価はオフラインで行う
- GitHub に載せるのはコード・集計結果・実験条件・データの出典
- 元の Gowalla の規約や第三者の権利の追加調査は、必須タスクにしない。Gowalla のチェックイン履歴を取得してオフラインで学習・評価する方法は、POI 推薦の研究で広く使われている（例：Flashback）。ただし、先行事例の多くは SNAP 版で本データと同じではなく、利用実績は利用許諾の証明にはならない

## 制約

- 元データ（Gowalla サービス、2012 年に終了）の利用規約や第三者の権利は確認できていない
- SNAP 版 Gowalla とは ID の互換性が確認できないため、SNAP の交友関係グラフとは結合しない
- 現在の OSM を過去の地点カテゴリの正解ラベルとして使わない
- 公開 Nominatim への大量・体系的な照会は行わない
- 個人を特定できるような詳細な移動履歴は公開しない（図や API でも、個々のユーザーの軌跡をそのまま出さない）

## 生データの扱い

- 生データはリポジトリに含めない（`data/raw/` は Git 管理外）
- 取得スクリプトは `src/data/download.py`。取得元は Zenodo（v1.0.0）で、zip の md5 と、取り出したファイルの SHA256 を確認する
- GitHub から取得したファイルと Zenodo の収録ファイルは、CSV と JSON の SHA256 が一致した（2026-12-27、取得スクリプトで照合）

## 取得記録

- 取得元：GitHub（commit `10d5ed5`）
- 取得日時：2026-12-27T01:46:58Z
- zip は `Gowalla_checkins_NY.zip` に名前を変えて保存した。展開した CSV は元の名前のまま
- 2026-12-27T14:07Z ごろ、取得スクリプトで Zenodo（v1.0.0）から取得し直した。zip の md5 と、CSV・JSON の SHA256 が下記と一致した

SHA256：

```
0e781a29cd46dd50731dfef2fed9715fca49c6848f07a6b920bffad3a2a92abf  Gowalla_checkins_NY.zip
0ccd7489733f5f4bca29749e914fc9d54358b00d3b7d71c610c079db8fce49a3  Gowalla_checkins_New York-Newark-Jersey City, NY-NJ-PA.csv
21cc77b3b2b7e2ab9eada00dd44b16c8405adb2c80796d6fa49f4c0522d041f4  README.md
5b9a878217739c27e1b5732ebf26e0fc468e98c4a4ee383baba9156e746b070b  gowalla_categories_readjusted.json
da34243e56b3ea4d3f7d44e953a9645459c1141c225a65c53b041866da74ac87  gowalla_category_structure.json
```

## 前処理

`src/data/preprocess.py` で、生データから処理済みのチェックイン表と地点表を作る。設定は `configs/preprocess.yaml`。処理済みデータの品質の実測結果は [data-quality.md](data-quality.md)。

```sh
uv run python -m src.data.download    # 生データの取得（data/raw/gowalla_ny/）
uv run python -m src.data.preprocess  # 前処理（data/processed/gowalla_ny/）
```

処理の内容：

- 完全に同じ行（ユーザー・地点・時刻が同じ）を除く。568 行（0.07%）
- 対象都市圏の範囲（緯度 39.4〜41.7、経度 -75.5〜-71.7）の外のチェックインを異常座標として除く。現在のデータでは 0 行。生データはすでに対象都市圏で抽出済み
- 時刻は現地時間（タイムゾーンなし）のまま扱う。SNAP 版（UTC）とは結合しないため、変換しない
  - 夏時間の切り替えにより、ニューヨークの時刻としては存在しない時刻が 29 件、二通りに読める時刻が 16 件ある（処理済みデータ、全体の 0.0091%。連続チェックインを除く前は 44 件・20 件）。行は除かず、並び順は時刻の表記どおりとする。時間帯・曜日の特徴は現地時間のまま使う
  - 経過時間は、次の規則で UTC に変換してから計算する（`src/data/preprocess.py` の `to_utc`。下の連続チェックインの判定にも使う）。存在しない時刻は切り替え後の時刻に寄せ、二通りに読める時刻は夏時間側として読む。本当の時刻との差は最大1時間程度。この規則では現地時間の順序が UTC でも保たれるため、並び順は変わらない。経過時間は絶対時刻の差で計算し、現地時間は時間帯・曜日の特徴にだけ使うのは、POI 推薦の実装でも一般的なやり方（Flashback は Unix 秒の差で時間差を計算する）

    ```python
    t.dt.tz_localize("America/New_York", nonexistent="shift_forward", ambiguous=True)
    ```
- ユーザー・時刻の順に並べる。同じ時刻の行は元の順序を保つ
- 同じユーザーの直前の行から 10 分未満（UTC に変換した経過時間）のチェックインを除く。292,661 行（37.1%）。#20 の実測で、1 分未満の連続チェックインの多くが別の地点への移動で、11.8% は時速 300 km を超えるなど、実際の訪問と考えにくかったため。閾値は論文と同じ。直前の行は、この処理で除く行も含めて数える（例：0 分・9 分・19 分の3行なら 9 分の行だけを除く）
- カテゴリは `ast.literal_eval` で解析する（`eval` は使わない）

カテゴリの扱い：

- 全行・全地点でカテゴリは1つ。複数ある場合や、1つの地点に複数の座標・カテゴリがある場合はエラーにする
- データ中の 321 カテゴリは、すべて論文の調整版（`gowalla_categories_readjusted.json`）にある
- 公式の階層（`gowalla_category_structure.json`）にないカテゴリが 86 種類（83,403 行）ある。Starbucks のようなブランド名で、調整版の木で親をたどり、最初に公式階層にあるカテゴリにまとめる（例：Starbucks → Coffee Shop）
- カテゴリ名は木の名前にそろえる（データでは同じ ID に別名が付いていることがある。例：ID 18 は Asian / Asian Food）
- 公式階層と調整版で、最上位が異なるカテゴリがある（例：Nightlife → Entertainment、Hotel は Travel → Residence）
- 同じ ID が木の複数の枝にあるカテゴリがある。木を上から順にたどって最初に出てきた枝を使う。最上位まで変わるのは Vineyard（ID 157、Food と Outdoors）だけで、Food になる。ほかは中間の階層が違うだけで、出力は変わらない

出力：

| ファイル | 列 | 件数 |
| --- | --- | --- |
| `checkins.csv` | `userid`, `placeid`, `datetime`（現地時間） | 495,346 |
| `places.csv` | `placeid`, `lat`, `lng`, `category_id`, `category_name`（細分類。ブランド名を含む）, `category`（公式階層のカテゴリ）, `top_category`（公式階層の最上位）, `activity_type`（論文の7行動タイプ） | 47,170 |

SHA256（`data/processed/gowalla_ny/SHA256SUMS` にも出力する。`uv run pytest -m real_data` で確認できる）：

```
188e98ae870e61374b3db07a68416e0c204d029ff5ebeb3fba20a3f3b6908daa  checkins.csv
d764ffdb6ef345410a59cbc1cda660f68b40273d76597eddbd2d3acc2c22bf4e  places.csv
```
