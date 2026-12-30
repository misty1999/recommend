"""生データから処理済みのチェックイン表と地点表を作る。

使い方: uv run python -m src.data.preprocess
出力:
- checkins.csv: userid, placeid, datetime（現地時間）。ユーザー・時刻の順に整列
- places.csv: placeid, lat, lng, category_id, category_name, category, top_category, activity_type
- SHA256SUMS: 出力ファイルのハッシュ（再現できているかの確認用）
"""

import ast
import json
from pathlib import Path

import pandas as pd

from src.data.download import CHECKIN_CSV, READJUSTED_JSON, STRUCTURE_JSON, sha256_file, verify

TIMEZONE = "America/New_York"


def to_utc(datetimes: pd.Series) -> pd.Series:
    """現地時間（タイムゾーンなし）を UTC に変換する。経過時間の計算に使う。

    夏時間の切り替えで存在しない時刻は切り替え後の時刻に寄せ、二通りに読める時刻は夏時間側として読む。
    この規則では現地時間の順序が UTC でも保たれる。
    """
    local = datetimes.dt.tz_localize(TIMEZONE, nonexistent="shift_forward", ambiguous=True)
    return local.dt.tz_convert("UTC")


def parse_category(text: str) -> tuple[int, str]:
    """カテゴリの文字列から (カテゴリ ID, 名前) を取り出す。

    文字列は `[{'url': '/categories/199', 'name': 'Hotel'}]` 形式（Python リテラル）。
    """
    categories = ast.literal_eval(text)
    if len(categories) != 1:
        raise ValueError(f"カテゴリが1つではありません: {text}")
    category = categories[0]
    return category_id(category["url"]), category["name"]


def category_id(url: str) -> int:
    return int(url.removeprefix("/categories/"))


def flatten(nodes: list[dict], key: str, path: list[dict] | None = None) -> dict[int, list[dict]]:
    """カテゴリの木を「カテゴリ ID → 最上位からそのカテゴリまでのノードの列」に変換する。

    同じ ID が複数の枝にある場合は、木を上から順にたどって最初に出てきた枝を使う
    （例: Vineyard は Food と Outdoors の両方にあり、Food になる）。
    """
    path = path or []
    result = {}
    for node in nodes:
        node_path = path + [node]
        result.setdefault(category_id(node["url"]), node_path)
        for cid, child_path in flatten(node.get(key, []), key, node_path).items():
            result.setdefault(cid, child_path)
    return result


def build_category_table(structure: dict, readjusted: list[dict]) -> pd.DataFrame:
    """カテゴリ ID ごとに、細分類・公式階層の上位カテゴリ・行動タイプを対応付ける。

    - category_name: 細分類（ブランド名を含む）
    - category: 公式階層（gowalla_category_structure.json）にあるカテゴリ。
      ブランド名など公式階層にないものは、調整版の木で親をたどり、最初に公式階層にあるカテゴリにする
      （例: Starbucks → Coffee Shop）
    - top_category: 公式階層の最上位カテゴリ
    - activity_type: 論文の7行動タイプ（gowalla_categories_readjusted.json の最上位）
    """
    structure_paths = flatten(structure["spot_categories"], "spot_categories")
    readjusted_paths = flatten(readjusted, "spots_categories")
    rows = []
    for cid, path in readjusted_paths.items():
        ancestors = [category_id(node["url"]) for node in reversed(path)]
        base = next((a for a in ancestors if a in structure_paths), None)
        if base is None:
            # 調整版だけにある上位のカテゴリ（Residence など）。データでは使われていない
            continue
        rows.append(
            {
                "category_id": cid,
                "category_name": path[-1]["name"],
                "category": structure_paths[base][-1]["name"],
                "top_category": structure_paths[base][0]["name"],
                "activity_type": path[0]["name"],
            }
        )
    return pd.DataFrame(rows).sort_values("category_id", ignore_index=True)


def preprocess(
    raw: pd.DataFrame, categories: pd.DataFrame, config: dict
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """生のチェックイン表から、処理済みのチェックイン表と地点表を作る。"""
    df = raw[["userid", "placeid", "datetime", "lat", "lng", "spot_categories"]]
    if config["drop_duplicates"]:
        df = df.drop_duplicates()

    bbox = config["bbox"]
    inside = df["lat"].between(bbox["lat_min"], bbox["lat_max"]) & df["lng"].between(
        bbox["lng_min"], bbox["lng_max"]
    )
    df = df[inside]

    # 時刻は現地時間（タイムゾーンなし）のまま扱う。同じ時刻の行は元の順序を保つ
    df = df.assign(datetime=pd.to_datetime(df["datetime"], format="%Y-%m-%d %H:%M:%S"))
    df = df.sort_values(["userid", "datetime"], kind="stable", ignore_index=True)

    # 同じユーザーの直前の行から min_gap_minutes 分未満のチェックインを除く
    # （実際の訪問と考えにくいため。0 なら除かない）。経過時間は UTC に変換して計算する
    gap = to_utc(df["datetime"]).groupby(df["userid"]).diff()
    df = df[~(gap < pd.Timedelta(minutes=config["min_gap_minutes"]))].reset_index(drop=True)
    checkins = df[["userid", "placeid", "datetime"]]

    places = df[["placeid", "lat", "lng", "spot_categories"]].drop_duplicates()
    if places["placeid"].duplicated().any():
        raise ValueError("座標またはカテゴリが複数ある地点があります")
    parsed = places["spot_categories"].map(parse_category)
    places = places.assign(category_id=parsed.map(lambda x: x[0])).drop(columns="spot_categories")
    places = places.merge(categories, on="category_id", how="left", validate="many_to_one")
    if places["category_name"].isna().any():
        raise ValueError("カテゴリ表に対応付けられないカテゴリがあります")
    places = places.sort_values("placeid", ignore_index=True)
    return checkins, places


def run(config: dict) -> None:
    raw_dir = Path(config["raw_dir"])
    # 生データが記録と違う場合は、出力を更新せずに止める
    verify(raw_dir)
    raw = pd.read_csv(raw_dir / CHECKIN_CSV, index_col=0)
    with open(raw_dir / STRUCTURE_JSON, encoding="utf-8") as f:
        structure = json.load(f)
    with open(raw_dir / READJUSTED_JSON, encoding="utf-8") as f:
        readjusted = json.load(f)

    checkins, places = preprocess(raw, build_category_table(structure, readjusted), config)

    out_dir = Path(config["processed_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    checkins.to_csv(out_dir / "checkins.csv", index=False, lineterminator="\n")
    places.to_csv(out_dir / "places.csv", index=False, lineterminator="\n")
    sums = [f"{sha256_file(out_dir / name)}  {name}\n" for name in ["checkins.csv", "places.csv"]]
    (out_dir / "SHA256SUMS").write_text("".join(sums), encoding="utf-8")
    print(f"チェックイン {len(checkins)} 件, 地点 {len(places)} 件を {out_dir} に出力しました")
    print("".join(sums), end="")


if __name__ == "__main__":
    from src.config import load_config

    run(load_config("configs/preprocess.yaml"))
