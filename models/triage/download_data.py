"""Download the UNSW-NB15 flow records and verify them before use.

Only a table of records is fetched (Parquet). The raw packet captures are
deliberately not used, because they can contain real malware.

Dataset: Moustafa & Slay, "UNSW-NB15", MilCIS 2015. Free for academic research.
"""
import hashlib
import sys
import urllib.request
from pathlib import Path

REVISION = "35a6fed1d26b7cca1076e9d9f97674701cdb40c2"
URL = (
    "https://huggingface.co/datasets/research-simulation26/unsw-nb15-parquet"
    f"/resolve/{REVISION}/raw_data.parquet"
)
SHA256 = "499b3220bafaf7f6e793dc31cda7861d49f31d96a2a1deda217d307c570260f3"
SIZE = 129_806_996
TARGET = Path(__file__).resolve().parents[2] / "data" / "unsw_nb15_raw.parquet"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    if TARGET.exists() and sha256(TARGET) == SHA256:
        print("Already downloaded and verified:", TARGET)
        return
    TARGET.parent.mkdir(exist_ok=True)
    part = TARGET.with_suffix(".part")
    with urllib.request.urlopen(URL, timeout=60) as r, part.open("wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
            if f.tell() > SIZE:
                break
    if part.stat().st_size != SIZE or sha256(part) != SHA256:
        part.unlink()
        sys.exit("Download does not match the expected fingerprint. File deleted.")
    part.replace(TARGET)
    print("Downloaded and verified:", TARGET)


if __name__ == "__main__":
    main()
