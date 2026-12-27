import hashlib
import io
import zipfile

import pytest

from src.data import download
from src.data.download import (
    CHECKIN_CSV,
    CHECKIN_ZIP,
    READJUSTED_JSON,
    STRUCTURE_JSON,
    extract,
    sha256_file,
    verify,
)


def make_zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_extract(tmp_path):
    inner = make_zip({CHECKIN_CSV: b"csv"})
    folder = "piggyzxx-gowalla_check_in_dataset-10d5ed5"
    archive = make_zip(
        {
            f"{folder}/{CHECKIN_ZIP}": inner,
            f"{folder}/{STRUCTURE_JSON}": b"structure",
            f"{folder}/{READJUSTED_JSON}": b"readjusted",
            f"{folder}/README.md": b"readme",
        }
    )

    extract(archive, tmp_path)

    assert (tmp_path / CHECKIN_CSV).read_bytes() == b"csv"
    assert (tmp_path / STRUCTURE_JSON).read_bytes() == b"structure"
    assert (tmp_path / READJUSTED_JSON).read_bytes() == b"readjusted"


def test_download_keeps_existing_files_on_hash_mismatch(tmp_path, monkeypatch):
    folder = "piggyzxx-gowalla_check_in_dataset-10d5ed5"
    archive = make_zip(
        {
            f"{folder}/{CHECKIN_ZIP}": make_zip({CHECKIN_CSV: b"new"}),
            f"{folder}/{STRUCTURE_JSON}": b"new",
            f"{folder}/{READJUSTED_JSON}": b"new",
        }
    )
    monkeypatch.setattr(download.urllib.request, "urlopen", lambda url: io.BytesIO(archive))
    monkeypatch.setattr(download, "ZENODO_MD5", hashlib.md5(archive).hexdigest())
    (tmp_path / CHECKIN_CSV).write_bytes(b"old")

    with pytest.raises(ValueError):
        download.download(tmp_path)

    assert (tmp_path / CHECKIN_CSV).read_bytes() == b"old"


def test_verify(tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_bytes(b"a")
    monkeypatch.setattr(download, "EXPECTED_SHA256", {"a.txt": sha256_file(tmp_path / "a.txt")})
    verify(tmp_path)

    monkeypatch.setattr(download, "EXPECTED_SHA256", {"a.txt": "0" * 64})
    with pytest.raises(ValueError):
        verify(tmp_path)
