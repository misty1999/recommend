"""処理済みのチェックイン表を、時刻で訓練・検証・テストに分ける。

使い方: uv run python -m src.data.split
出力:
- train.csv: userid, placeid, datetime。訓練期間の行を、訓練の中だけで絞り込んだもの
- valid.csv, test.csv: userid, placeid, datetime, known。期間の行をすべて残す。
  known はユーザーと地点の両方が train.csv にある行（主な評価の対象）
- SHA256SUMS: 出力ファイルのハッシュ（再現できているかの確認用）

候補集合は train.csv に出てくる地点とする。
"""

from pathlib import Path

import pandas as pd

from src.data.download import sha256_file

SPLIT_FILES = ["train.csv", "valid.csv", "test.csv"]


def split_by_time(
    checkins: pd.DataFrame, valid_start: str, test_start: str
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """全ユーザー共通の境界で分ける。境界ちょうどの行は後ろの期間に入る。"""
    valid_start = pd.Timestamp(valid_start)
    test_start = pd.Timestamp(test_start)
    if valid_start >= test_start:
        raise ValueError("valid_start は test_start より前にしてください")
    t = checkins["datetime"]
    train = checkins[t < valid_start]
    valid = checkins[(t >= valid_start) & (t < test_start)]
    test = checkins[t >= test_start]
    return train, valid, test


def filter_train(train: pd.DataFrame, min_place: int, min_user: int) -> pd.DataFrame:
    """チェックインが min_place 件未満の地点を除き、次に min_user 件未満のユーザーを除く。

    どちらも 1 回だけ行う。ユーザーを除いた後に min_place 件未満になる地点は残る。
    """
    place_counts = train["placeid"].map(train["placeid"].value_counts())
    train = train[place_counts >= min_place]
    user_counts = train["userid"].map(train["userid"].value_counts())
    return train[user_counts >= min_user]


def mark_known(df: pd.DataFrame, train: pd.DataFrame) -> pd.DataFrame:
    """ユーザーと地点の両方が訓練データにある行に known=True を付ける。"""
    known = df["userid"].isin(train["userid"]) & df["placeid"].isin(train["placeid"])
    return df.assign(known=known)


def split(checkins: pd.DataFrame, config: dict) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    train, valid, test = split_by_time(checkins, config["valid_start"], config["test_start"])
    train = filter_train(train, config["min_place_checkins"], config["min_user_checkins"])
    return train, mark_known(valid, train), mark_known(test, train)


def run(config: dict) -> None:
    checkins = pd.read_csv(Path(config["processed_dir"]) / "checkins.csv", parse_dates=["datetime"])
    train, valid, test = split(checkins, config)

    out_dir = Path(config["split_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, df in zip(SPLIT_FILES, [train, valid, test], strict=True):
        df.to_csv(out_dir / name, index=False, lineterminator="\n")
    sums = [f"{sha256_file(out_dir / name)}  {name}\n" for name in SPLIT_FILES]
    (out_dir / "SHA256SUMS").write_text("".join(sums), encoding="utf-8")

    print(
        f"訓練 {len(train)} 件・{train['userid'].nunique()} ユーザー・"
        f"{train['placeid'].nunique()} 地点（候補集合）"
    )
    for name, df in [("検証", valid), ("テスト", test)]:
        known = df[df["known"]]
        # 境界の設定によっては期間が空になる
        share = f"{len(known) / len(df):.1%}" if len(df) else "―"
        print(
            f"{name} {len(df)} 件のうち評価対象 {len(known)} 件（{share}・"
            f"{known['userid'].nunique()} ユーザー）。"
            f"ユーザーが訓練にない {(~df['userid'].isin(train['userid'])).sum()} 件、"
            f"地点が訓練にない {(~df['placeid'].isin(train['placeid'])).sum()} 件"
        )
    print(f"{out_dir} に出力しました")
    print("".join(sums), end="")


if __name__ == "__main__":
    from src.config import load_config

    run(load_config("configs/split.yaml"))
