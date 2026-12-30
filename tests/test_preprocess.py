import pandas as pd
import pytest

from src.data.preprocess import build_category_table, flatten, parse_category, preprocess

STRUCTURE = {
    "spot_categories": [
        {
            "name": "Food",
            "url": "/categories/1",
            "spot_categories": [{"name": "Coffee Shop", "url": "/categories/10"}],
        },
        {"name": "Travel", "url": "/categories/2", "spot_categories": []},
    ]
}
READJUSTED = [
    {
        "name": "Food",
        "url": "/categories/1",
        "spots_categories": [
            {
                "name": "Coffee Shop",
                "url": "/categories/10",
                "spots_categories": [
                    {"name": "Starbucks", "url": "/categories/100", "spots_categories": []}
                ],
            }
        ],
    },
    {
        "name": "Residence",
        "url": "/categories/3",
        "spots_categories": [{"name": "Travel", "url": "/categories/2", "spots_categories": []}],
    },
]
CONFIG = {
    "drop_duplicates": True,
    "bbox": {"lat_min": 40.0, "lat_max": 41.0, "lng_min": -75.0, "lng_max": -73.0},
    "min_gap_minutes": 10,
}


def category_text(cid, name):
    return str([{"url": f"/categories/{cid}", "name": name}])


def test_parse_category():
    assert parse_category("[{'url': '/categories/199', 'name': 'Hotel'}]") == (199, "Hotel")


def test_parse_category_rejects_multiple():
    text = "[{'url': '/categories/1', 'name': 'A'}, {'url': '/categories/2', 'name': 'B'}]"
    with pytest.raises(ValueError):
        parse_category(text)


def test_parse_category_does_not_eval():
    with pytest.raises(ValueError):
        parse_category("__import__('os').getcwd()")


def test_build_category_table():
    table = build_category_table(STRUCTURE, READJUSTED).set_index("category_id")

    # ブランド名は公式階層にある親カテゴリにまとめる
    assert table.loc[100].to_dict() == {
        "category_name": "Starbucks",
        "category": "Coffee Shop",
        "top_category": "Food",
        "activity_type": "Food",
    }
    # 公式階層と調整版で最上位が違うカテゴリ
    assert table.loc[2, "top_category"] == "Travel"
    assert table.loc[2, "activity_type"] == "Residence"
    # 公式階層に対応しない調整版の最上位は含めない
    assert 3 not in table.index


def test_flatten_uses_first_branch():
    # 同じ ID が複数の枝にある場合は、最初に出てきた枝を使う
    vineyard = {"name": "Vineyard", "url": "/categories/9"}
    tree = [
        {"name": "Food", "url": "/categories/1", "c": [vineyard]},
        {"name": "Outdoors", "url": "/categories/2", "c": [vineyard]},
    ]

    assert [node["name"] for node in flatten(tree, "c")[9]] == ["Food", "Vineyard"]


def test_preprocess():
    raw = pd.DataFrame(
        {
            "userid": [2, 1, 1, 1, 1],
            "placeid": [20, 10, 20, 10, 30],
            "datetime": [
                "2010-01-01 00:00:00",
                "2010-01-02 00:00:00",
                "2010-01-01 00:00:00",
                "2010-01-02 00:00:00",
                "2010-01-03 00:00:00",
            ],
            "lat": [40.5, 40.7, 40.5, 40.7, 45.0],
            "lng": [-74.0, -73.9, -74.0, -73.9, -74.0],
            "spot_categories": [
                category_text(2, "Travel"),
                category_text(100, "Starbucks"),
                category_text(2, "Travel"),
                category_text(100, "Starbucks"),
                category_text(10, "Coffee Shop"),
            ],
        }
    )
    categories = build_category_table(STRUCTURE, READJUSTED)

    checkins, places = preprocess(raw, categories, CONFIG)

    # 重複行と範囲外の行を除き、ユーザー・時刻の順に並べる
    checkins = checkins.assign(datetime=checkins["datetime"].dt.strftime("%Y-%m-%d %H:%M:%S"))
    assert checkins.values.tolist() == [
        [1, 20, "2010-01-01 00:00:00"],
        [1, 10, "2010-01-02 00:00:00"],
        [2, 20, "2010-01-01 00:00:00"],
    ]
    assert places["placeid"].tolist() == [10, 20]
    assert places.loc[0, "category"] == "Coffee Shop"


def test_preprocess_drops_short_gaps():
    raw = pd.DataFrame(
        {
            "userid": [1, 1, 1, 2],
            "placeid": [10, 20, 30, 20],
            # ユーザー 1 の 2 行目は直前から 9 分、3 行目は直前（除いた行）から 10 分
            "datetime": [
                "2010-01-01 00:00:00",
                "2010-01-01 00:09:00",
                "2010-01-01 00:19:00",
                "2010-01-01 00:05:00",
            ],
            "lat": [40.5, 40.6, 40.7, 40.6],
            "lng": [-74.0, -74.0, -74.0, -74.0],
            "spot_categories": [
                category_text(2, "Travel"),
                category_text(100, "Starbucks"),
                category_text(10, "Coffee Shop"),
                category_text(100, "Starbucks"),
            ],
        }
    )

    checkins, places = preprocess(raw, build_category_table(STRUCTURE, READJUSTED), CONFIG)

    assert checkins[["userid", "placeid"]].values.tolist() == [[1, 10], [1, 30], [2, 20]]
    # 除いた行にしか出てこない地点も、ほかのユーザーの行があれば残る
    assert places["placeid"].tolist() == [10, 20, 30]


def test_preprocess_measures_gaps_in_utc():
    raw = pd.DataFrame(
        {
            "userid": [1, 1],
            "placeid": [10, 30],
            # 夏時間の開始日。現地時間では 65 分差だが、実際の経過時間は 5 分
            "datetime": ["2010-03-14 01:55:00", "2010-03-14 03:00:00"],
            "lat": [40.5, 40.7],
            "lng": [-74.0, -74.0],
            "spot_categories": [category_text(2, "Travel"), category_text(10, "Coffee Shop")],
        }
    )

    checkins, _ = preprocess(raw, build_category_table(STRUCTURE, READJUSTED), CONFIG)

    assert checkins["placeid"].tolist() == [10]


def test_preprocess_rejects_place_with_two_categories():
    raw = pd.DataFrame(
        {
            "userid": [1, 2],
            "placeid": [10, 10],
            "datetime": ["2010-01-01 00:00:00", "2010-01-02 00:00:00"],
            "lat": [40.5, 40.5],
            "lng": [-74.0, -74.0],
            "spot_categories": [category_text(2, "Travel"), category_text(100, "Starbucks")],
        }
    )

    with pytest.raises(ValueError):
        preprocess(raw, build_category_table(STRUCTURE, READJUSTED), CONFIG)


def test_preprocess_rejects_unknown_category():
    raw = pd.DataFrame(
        {
            "userid": [1],
            "placeid": [10],
            "datetime": ["2010-01-01 00:00:00"],
            "lat": [40.5],
            "lng": [-74.0],
            "spot_categories": [category_text(999, "Unknown")],
        }
    )

    with pytest.raises(ValueError):
        preprocess(raw, build_category_table(STRUCTURE, READJUSTED), CONFIG)
