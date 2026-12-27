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
        "547ca159645b2505ddea1162a701cd4bda973ad49be508b80796ef9720924347"
    )
    assert sha256_file(tmp_path / "places.csv") == (
        "e78948c5404b00ff876b4fbe7a6f29f38456640f943e5de3fad68f33f5fd0627"
    )
