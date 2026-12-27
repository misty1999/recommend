from pathlib import Path

import yaml


def load_config(path: str | Path) -> dict:
    """YAML の設定ファイルを読み込んで dict で返す。"""
    with open(path, encoding="utf-8") as f:
        config = yaml.safe_load(f)
    if config is None:
        return {}
    return config
