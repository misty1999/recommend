import pytest

from src.config import load_config
from src.data.download import sha256_file
from src.data.split import SPLIT_FILES, run

pytestmark = pytest.mark.real_data

# docs/data.md に記録した分割済みデータのハッシュ
EXPECTED_SHA256 = {
    "train.csv": "cf7ff1443490664f03e4a55da4bfc120ee32e3af0e89b9da672abce1aa6285a3",
    "valid.csv": "310b4944a39c52e13830b4a562174accd058d15717f1c7c1e0d4e894c0ad0095",
    "test.csv": "1c40e583803b2128f9df89410ed590c98cd6990f0a11905f629b45398e4bb650",
}


def test_split_is_reproducible(tmp_path):
    config = load_config("configs/split.yaml")
    config["split_dir"] = tmp_path

    run(config)

    for name in SPLIT_FILES:
        assert sha256_file(tmp_path / name) == EXPECTED_SHA256[name]
