# データの出典と利用条件

更新日：2026-12-30

採用データは、地点カテゴリ付き Gowalla（ニューヨーク都市圏, Zhao & Gao 2025）です。データ・論文ともに CC BY 4.0 が適用されており、出典・ライセンス・加工した旨を表示すれば利用および加工が可能です。ただし、元の Gowalla サービスの規約や第三者の権利は確認できていません（「制約」を参照）。

## 採用データ

- 対象：New York-Newark-Jersey City, NY-NJ-PA 都市圏、2009-03〜2011-07
- 規模：788,575 チェックイン / 20,944 ユーザー / 50,790 地点（取得したファイルを直接集計）
- 列：`userid`（匿名化済み）、`placeid`、`datetime`（現地時間）、`lat`、`lng`、`spot_categories`
- 付属ファイル：`gowalla_category_structure.json`（Gowalla 公式の多階層分類）、`gowalla_categories_readjusted.json`（論文の手動調整版）

採用理由：

- 全チェックインに地点カテゴリが付与されており、カテゴリを活用したユーザーモデリングができるため
- 1都市圏・約 79 万件の規模であり、ローカル1台の計算環境で扱えるため
- 公開先とライセンス（CC BY 4.0）が明示されているため

## 出典

| 種類 | 内容 |
| --- | --- |
| 論文 | Rui Zhao, Yong Gao. *Discovering activity transition patterns in social media check-in behavior via temporal activity motifs*. Scientific Reports 15, 29030 (2025). https://doi.org/10.1038/s41598-025-14843-x |
| データ（Zenodo） | Zhao, R., & Gao, Y. (2025). Gowalla check-in dataset (Version v1.0.0) [Dataset]. Zenodo. https://doi.org/10.5281/zenodo.15067024 |
| データ（GitHub） | https://github.com/piggyzxx/gowalla_check_in_dataset （commit `10d5ed50fc73c71524119cbd57812478da4ab236`） |

- Zenodo の DOI は2つ存在します。`10.5281/zenodo.15067023` は全バージョン共通、`10.5281/zenodo.15067024` は v1.0.0 専用です。再現性を確保するため、本プロジェクトでは v1.0.0 専用の DOI を記載します。
- 論文の Data availability には「The datasets generated and/or analyzed during the current study are available in the Zenodo repository, https://doi.org/10.5281/zenodo.15067023.」と記載されており、論文と Zenodo のデータが対応しています。
- Zenodo の zip に含まれるフォルダ名は `piggyzxx-gowalla_check_in_dataset-10d5ed5` であり、GitHub の commit と一致します。
- Zenodo と GitHub の README では、論文名が「…in check-in data through temporal activity motifs」となっています。引用には論文の正式タイトルを使用します。

## 利用条件

| 対象 | ライセンス | 確認方法 |
| --- | --- | --- |
| データ（Zenodo v1.0.0） | CC BY 4.0（Creative Commons Attribution 4.0 International） | 2026-12-27 にレコードページを目視で確認（スクリーンショットは #18 のコメントに添付） |
| 論文 | CC BY 4.0 | Crossref のメタデータで確認 |
| GitHub のデータ | ライセンスファイルの記載なし。README にも利用条件の記載なし | リポジトリを確認 |

GitHub 版にはライセンスの記載がないため、ライセンスの根拠は Zenodo とします。

## クレジット表記の方針

README の「データ」の節に以下を記載します（CC BY 4.0 の表示義務）。

- 論文および Zenodo（v1.0.0 専用 DOI）の出典
- ライセンスが CC BY 4.0 であること、およびライセンスへのリンク
- 本リポジトリで前処理および加工を行っていること

## 利用方針

- 目的は非商用の個人学習およびポートフォリオとします。
- 生データはローカルで管理し、再配布は行いません。
- モデルの学習と評価はオフラインで実施します。
- GitHub に掲載するのは、コード、集計結果、実験条件、およびデータの出典のみとします。
- 元の Gowalla の規約や第三者の権利に関する追加調査は、必須タスクとはしません。Gowalla のチェックイン履歴を取得してオフラインで学習・評価する方法は、POI 推薦の研究で広く使われています（例：Flashback）。ただし、先行事例の多くは SNAP 版であり本データとは異なるため、利用実績は利用許諾の証明にはなりません。

## 制約

- 元データ（2012年に終了した Gowalla サービス）の利用規約や第三者の権利は確認できていません。
- SNAP 版 Gowalla とは ID の互換性が確認できないため、SNAP の交友関係グラフとは結合しません。
- 現在の OpenStreetMap（OSM）を、過去の地点カテゴリの正解ラベルとして使用しません。
- 公開されている Nominatim への大量かつ体系的な照会は行いません。
- 個人を特定できるような詳細な移動履歴は公開しません（図や API においても、個々のユーザーの軌跡をそのまま出力しません）。

## 生データの扱い

- 生データはリポジトリに含めません（`data/raw/` は Git 管理外とします）。
- 取得スクリプトは `src/data/download.py` です。取得元は Zenodo（v1.0.0）とし、zip ファイルの md5 と、抽出したファイルの SHA256 を確認します。
- GitHub から取得したファイルと Zenodo の収録ファイルについて、CSV と JSON の SHA256 が一致することを確認しました（2026-12-27、取得スクリプトで照合済み）。

## 取得記録

- 取得元：GitHub（commit `10d5ed5`）
- 取得日時：2026-12-27T01:46:58Z
- zip ファイルは `Gowalla_checkins_NY.zip` に名前を変更して保存しました。展開した CSV は元の名前のまま保持しています。
- 2026-12-27T14:07Z ごろ、取得スクリプトを用いて Zenodo（v1.0.0）から再取得を行いました。zip の md5 および CSV・JSON の SHA256 が、以下と一致することを確認しています。

SHA256：

```
0e781a29cd46dd50731dfef2fed9715fca49c6848f07a6b920bffad3a2a92abf  Gowalla_checkins_NY.zip
0ccd7489733f5f4bca29749e914fc9d54358b00d3b7d71c610c079db8fce49a3  Gowalla_checkins_New York-Newark-Jersey City, NY-NJ-PA.csv
21cc77b3b2b7e2ab9eada00dd44b16c8405adb2c80796d6fa49f4c0522d041f4  README.md
5b9a878217739c27e1b5732ebf26e0fc468e98c4a4ee383baba9156e746b070b  gowalla_categories_readjusted.json
da34243e56b3ea4d3f7d44e953a9645459c1141c225a65c53b041866da74ac87  gowalla_category_structure.json
```

## 前処理

`src/data/preprocess.py` により、生データから処理済みのチェックイン表と地点表を作成します。設定は `configs/preprocess.yaml` で行います。処理済みデータの品質の実測結果については [data-quality.md](data-quality.md) を参照してください。

```sh
uv run python -m src.data.download    # 生データの取得（data/raw/gowalla_ny/）
uv run python -m src.data.preprocess  # 前処理（data/processed/gowalla_ny/）
```

処理の内容：

- 完全に同一の行（ユーザー・地点・時刻がすべて同じ）を除外します（568 行、0.07%）。
- 対象都市圏の範囲（緯度 39.4〜41.7、経度 -75.5〜-71.7）の外にあるチェックインを異常座標として除外します（現在のデータでは 0 行。生データはすでに対象都市圏の範囲内で抽出済みです）。
- 時刻は現地時間（タイムゾーンなし）のまま扱います。SNAP 版（UTC）とは結合しないため、変換を行いません。
  - 夏時間の切り替えに起因して、ニューヨークの時刻として存在しない時刻が 29 件、二通りに解釈できる時刻が 16 件存在します（処理済みデータ、全体の 0.0091%。連続チェックインの除外前はそれぞれ 44 件、20 件）。該当行は除外せず、並び順は時刻の表記どおりとします。時間帯や曜日の特徴は現地時間のまま使用します。
  - 経過時間は、以下の規則に従って UTC に変換してから算出します（`src/data/preprocess.py` の `to_utc`。後述の連続チェックインの判定でも使用します）。存在しない時刻は切り替え後の時刻に寄せ、二通りに解釈できる時刻は夏時間側として扱います。実際の時刻との差は最大でも1時間程度です。この規則を適用すると現地時間の順序が UTC でも保たれるため、データの並び順は変わりません。経過時間を絶対時刻の差で計算しつつ、現地時間を時間帯や曜日の特徴の抽出にのみ使用することは、POI 推薦の実装において一般的なアプローチです（Flashback では Unix 秒の差で時間差を計算します）。

    ```python
    t.dt.tz_localize("America/New_York", nonexistent="shift_forward", ambiguous=True)
    ```
- ユーザー、時刻の順に並べ替えます。同じ時刻の行については、元の順序を維持します。
- 同じユーザーの直前の行から 10 分未満（UTC に変換した経過時間）のチェックインを除外します（292,661 行、37.1%）。#20 の実測調査において、1 分未満の連続チェックインの多くが別の地点への移動であり、11.8% は時速 300 km を超えるなど、実際の訪問とは考えにくいケースが含まれていたためです。閾値は論文の条件を踏襲しています。直前の行は、この処理によって除外される行も含めてカウントします（例：0 分、9 分、19 分の 3 行がある場合、9 分の行のみを除外します）。
- カテゴリは `ast.literal_eval` を用いて解析します（`eval` は使用しません）。

カテゴリの扱い：

- 全行および全地点において、カテゴリは 1 つのみとします。複数存在する場合や、1つの地点に複数の座標・カテゴリが紐づいている場合はエラーとします。
- データに含まれる 321 種類のカテゴリは、すべて論文の調整版（`gowalla_categories_readjusted.json`）に含まれています。
- 公式の階層（`gowalla_category_structure.json`）に存在しないカテゴリが 86 種類（83,403 行）あります。これらは Starbucks のようなブランド名であり、調整版のツリー構造で親をたどり、最初に公式階層に存在するカテゴリに統合します（例：Starbucks → Coffee Shop）。
- カテゴリ名はツリー上の表記に統一します（データ内で同じ ID に異なる別名が付いている場合があるため。例：ID 18 は Asian / Asian Food）。
- 公式階層と調整版の間で、最上位のカテゴリが異なるものが存在します（例：Nightlife → Entertainment、Hotel は Travel → Residence）。
- 同じ ID がツリー上の複数の枝に存在するカテゴリがあります。ツリーを上から順にたどって最初に見つかった枝を採用します。最上位のカテゴリまで変わるのは Vineyard（ID 157、Food と Outdoors）のみであり、最終的に Food に分類されます。それ以外は中間の階層が異なるだけであり、出力結果には影響しません。

出力：

| ファイル | 列 | 件数 |
| --- | --- | --- |
| `checkins.csv` | `userid`, `placeid`, `datetime`（現地時間） | 495,346 |
| `places.csv` | `placeid`, `lat`, `lng`, `category_id`, `category_name`（細分類。ブランド名を含む）, `category`（公式階層のカテゴリ）, `top_category`（公式階層の最上位）, `activity_type`（論文の7行動タイプ） | 47,170 |

SHA256（`data/processed/gowalla_ny/SHA256SUMS` にも出力されます。`uv run pytest -m real_data` で確認可能です）：

```
188e98ae870e61374b3db07a68416e0c204d029ff5ebeb3fba20a3f3b6908daa  checkins.csv
d764ffdb6ef345410a59cbc1cda660f68b40273d76597eddbd2d3acc2c22bf4e  places.csv
```