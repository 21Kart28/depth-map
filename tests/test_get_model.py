import hashlib

import get_model
import httpx
import pytest


@pytest.fixture
def download(monkeypatch, tmp_path):
    def download(content, expected):
        reply = httpx.Response(200, content=content, request=httpx.Request("GET", "http://test"))
        monkeypatch.setattr(get_model.httpx, "get", lambda url, **options: reply)
        digest = hashlib.sha256(expected).hexdigest()
        monkeypatch.setattr(get_model, "FILES", {"model.onnx": ("onnx/model.onnx", digest)})
        monkeypatch.setattr("sys.argv", ["get_model.py", str(tmp_path)])
        get_model.main()

    return download


def test_file_with_the_right_hash_is_kept(download, tmp_path):
    download(b"model", expected=b"model")
    assert (tmp_path / "model.onnx").read_bytes() == b"model"


def test_file_with_another_hash_is_not_written(download, tmp_path):
    with pytest.raises(SystemExit, match="not the file"):
        download(b"something else", expected=b"model")
    assert not (tmp_path / "model.onnx").exists()
