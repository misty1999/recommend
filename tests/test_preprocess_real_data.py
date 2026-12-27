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
        "395dad333e1cce780f09c504cdc4cbee1ef40746b0012865a6f0f38a0439cb50"
    )
