import pytest

from src.config import load_config


def test_load_config(tmp_path):
    path = tmp_path / "split.yaml"
    path.write_text("split:\n  train: 0.7\n  valid: 0.15\n", encoding="utf-8")

    assert load_config(path) == {"split": {"train": 0.7, "valid": 0.15}}


def test_load_empty_config(tmp_path):
    path = tmp_path / "empty.yaml"
    path.write_text("", encoding="utf-8")

    assert load_config(path) == {}


def test_load_non_mapping_config(tmp_path):
    path = tmp_path / "list.yaml"
    path.write_text("- train\n", encoding="utf-8")

    with pytest.raises(ValueError, match="辞書ではありません"):
        load_config(path)
