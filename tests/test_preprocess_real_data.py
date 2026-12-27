import pytest

from src.config import load_config
from src.data.download import sha256_file, verify
from src.data.preprocess import run

pytestmark = pytest.mark.real_data


def test_raw_data_matches_record():
    verify(load_config("configs/preprocess.yaml")["raw_dir"])


def test_preprocess_is_reproducible(tmp_path):
    config = load_config("configs/preprocess.yaml")
    config["processed_dir"] = tmp_path

    run(config)

    # docs/data.md に記録した処理済みデータのハッシュ
    assert sha256_file(tmp_path / "checkins.csv") == (
        "65e858a636e507db63817d55c088ef9ba9dcc36c8aaa3145e315bc6a533188f3"
    )
    assert sha256_file(tmp_path / "places.csv") == (
        "d764ffdb6ef345410a59cbc1cda660f68b40273d76597eddbd2d3acc2c22bf4e"
    )
