"""Download the sentence model behind DEPTHMAP_EMBEDDING_PROVIDER=local, 23.5 MB.

    python scripts/get_model.py [folder]

The model is all-MiniLM-L6-v2 (Apache-2.0), in the smaller form with 8-bit numbers. The commit and
the hashes are fixed, so everyone gets the files the numbers in docs/EVALS.md were measured with.
"""

import hashlib
import sys
from pathlib import Path

import httpx

from depthmap.config import Settings

SOURCE = (
    "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/"
    "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
)
# file name here -> (path in the source, sha256)
FILES = {
    "model.onnx": (
        "onnx/model_quint8_avx2.onnx",
        "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
    ),
    "tokenizer.json": (
        "tokenizer.json",
        "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    ),
}


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Settings().embedding_folder
    folder.mkdir(parents=True, exist_ok=True)
    for name, (path, expected) in FILES.items():
        reply = httpx.get(f"{SOURCE}/{path}", follow_redirects=True, timeout=60)
        reply.raise_for_status()
        if hashlib.sha256(reply.content).hexdigest() != expected:
            raise SystemExit(f"{path} is not the file this project was measured with")
        (folder / name).write_bytes(reply.content)
        print(f"{folder / name}: {len(reply.content):,} bytes")


if __name__ == "__main__":
    main()
