import pandas as pd
import pytest

from src.data.split import filter_train, run, split, split_by_time

CONFIG = {
    "valid_start": "2010-02-01 00:00:00",
    "test_start": "2010-03-01 00:00:00",
    "min_place_checkins": 2,
    "min_user_checkins": 2,
}


def checkins(rows):
    df = pd.DataFrame(rows, columns=["userid", "placeid", "datetime"])
    return df.assign(datetime=pd.to_datetime(df["datetime"]))


def test_split_by_time_puts_boundary_rows_in_later_period():
    df = checkins(
        [
            [1, 10, "2010-01-31 23:59:59"],
            [1, 10, "2010-02-01 00:00:00"],
            [1, 10, "2010-02-28 23:59:59"],
            [1, 10, "2010-03-01 00:00:00"],
        ]
    )

    train, valid, test = split_by_time(df, CONFIG["valid_start"], CONFIG["test_start"])

    assert train.index.tolist() == [0]
    assert valid.index.tolist() == [1, 2]
    assert test.index.tolist() == [3]


def test_split_by_time_rejects_reversed_boundaries():
    with pytest.raises(ValueError):
        split_by_time(checkins([]), CONFIG["test_start"], CONFIG["valid_start"])


def test_filter_train_removes_places_then_users_once():
    df = checkins(
        [
            # 地点 10 は 3 件、地点 20 は 1 件（除く）、地点 30 は 2 件
            [1, 10, "2010-01-01"],
            [1, 10, "2010-01-02"],
            [2, 10, "2010-01-03"],
            [2, 20, "2010-01-04"],
            [2, 30, "2010-01-05"],
            [3, 30, "2010-01-06"],
        ]
    )

    train = filter_train(df, min_place=2, min_user=2)

    # ユーザー 3 は地点を除いた後も 1 件なので除く。その結果、地点 30 は 1 件になるが残る
    assert train[["userid", "placeid"]].values.tolist() == [[1, 10], [1, 10], [2, 10], [2, 30]]


def test_split_filters_with_training_period_only():
    df = checkins(
        [
            [1, 10, "2010-01-01"],
            [1, 10, "2010-01-02"],
            [1, 20, "2010-01-03"],
            # 地点 20 は訓練に 1 件しかない。検証・テストの行があっても訓練から除く
            [1, 20, "2010-02-01"],
            [1, 20, "2010-03-01"],
            [1, 20, "2010-03-02"],
            # ユーザー 2 は訓練にいない
            [2, 10, "2010-03-03"],
        ]
    )

    train, valid, test = split(df, CONFIG)

    assert train["placeid"].tolist() == [10, 10]
    assert train["datetime"].max() < pd.Timestamp(CONFIG["valid_start"])
    assert valid["known"].tolist() == [False]
    assert test["known"].tolist() == [False, False, False]


def test_split_marks_rows_known_in_training():
    df = checkins(
        [
            [1, 10, "2010-01-01"],
            [1, 10, "2010-01-02"],
            [1, 10, "2010-02-01"],
            [1, 10, "2010-03-01"],
        ]
    )

    _, valid, test = split(df, CONFIG)

    assert valid["known"].tolist() == [True]
    assert test["known"].tolist() == [True]


def test_run_handles_empty_period(tmp_path):
    # テスト期間に行がない境界でも、出力と集計の表示まで終わる
    rows = [[1, 10, "2010-01-01"], [1, 10, "2010-01-02"], [1, 10, "2010-02-01"]]
    checkins(rows).to_csv(tmp_path / "checkins.csv", index=False)
    config = {**CONFIG, "processed_dir": tmp_path, "split_dir": tmp_path / "split"}

    run(config)

    assert pd.read_csv(tmp_path / "split" / "test.csv").empty
