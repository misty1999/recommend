"""Zenodo から生データ（Gowalla check-in dataset v1.0.0）を取得する。

使い方: uv run python -m src.data.download
"""

import hashlib
import io
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ZENODO_URL = (
    "https://zenodo.org/records/15067024/files/piggyzxx/gowalla_check_in_dataset-v1.0.0.zip"
    "?download=1"
)
ZENODO_MD5 = "38cdb11fa19dbaaddd16200e3e021654"
CHECKIN_ZIP = "Gowalla_checkins_New York-Newark-Jersey City, NY-NJ-PA.zip"
CHECKIN_CSV = "Gowalla_checkins_New York-Newark-Jersey City, NY-NJ-PA.csv"
STRUCTURE_JSON = "gowalla_category_structure.json"
READJUSTED_JSON = "gowalla_categories_readjusted.json"

# 取得したファイルの SHA256（docs/data.md の取得記録と同じ値）
EXPECTED_SHA256 = {
    CHECKIN_CSV: "0ccd7489733f5f4bca29749e914fc9d54358b00d3b7d71c610c079db8fce49a3",
    READJUSTED_JSON: "5b9a878217739c27e1b5732ebf26e0fc468e98c4a4ee383baba9156e746b070b",
    STRUCTURE_JSON: "da34243e56b3ea4d3f7d44e953a9645459c1141c225a65c53b041866da74ac87",
}


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def extract(archive: bytes, raw_dir: str | Path) -> None:
    """Zenodo の zip からチェックインの CSV とカテゴリの JSON を raw_dir に取り出す。"""
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(archive)) as outer:
        # zip の中身は「piggyzxx-gowalla_check_in_dataset-<commit>/」フォルダの下にある
        members = {Path(name).name: name for name in outer.namelist()}
        for name in [STRUCTURE_JSON, READJUSTED_JSON]:
            (raw_dir / name).write_bytes(outer.read(members[name]))
        inner = outer.read(members[CHECKIN_ZIP])
    with zipfile.ZipFile(io.BytesIO(inner)) as z:
        (raw_dir / CHECKIN_CSV).write_bytes(z.read(CHECKIN_CSV))


def verify(raw_dir: str | Path) -> None:
    """取り出したファイルの SHA256 が記録と一致するか確認する。"""
    for name, expected in EXPECTED_SHA256.items():
        actual = sha256_file(Path(raw_dir) / name)
        if actual != expected:
            raise ValueError(f"SHA256 が一致しません: {name} ({actual})")


def download(raw_dir: str | Path) -> None:
    with urllib.request.urlopen(ZENODO_URL) as res:
        archive = res.read()
    md5 = hashlib.md5(archive).hexdigest()
    if md5 != ZENODO_MD5:
        raise ValueError(f"Zenodo の zip の md5 が一致しません: {md5}")
    # 照合に失敗したときに既存の生データを上書きしないよう、一時ディレクトリで照合してから配置する。
    # 一時ディレクトリは保存先の中に作り、同じファイルシステム上で置き換える
    Path(raw_dir).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=raw_dir) as tmp:
        extract(archive, tmp)
        verify(tmp)
        for name in EXPECTED_SHA256:
            (Path(tmp) / name).replace(Path(raw_dir) / name)


if __name__ == "__main__":
    from src.config import load_config

    config = load_config("configs/preprocess.yaml")
    download(config["raw_dir"])
    print(f"取得しました: {config['raw_dir']}")
