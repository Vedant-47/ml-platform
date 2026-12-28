"""Cut the dataset to the 18 February hours and sample the project uses, and store it.

The cluster's jobs read this small file instead of the full 130 MB one.
"""
import tempfile
from pathlib import Path

import duckdb

import data
from train import storage


def main(sample: float = 0.4) -> None:
    out = Path(tempfile.mkdtemp()) / "triage.parquet"
    duckdb.connect(config={"memory_limit": "700MB"}).execute(f"""
        copy (select * from read_parquet('{data.DATA.as_posix()}')
              where "Stime"::bigint >= {data.HOUR_ZERO}
                and hash(srcip, sport, dstip, dsport, "Stime", dur) % 1000 < {int(sample * 1000)})
        to '{out.as_posix()}' (format parquet, compression zstd)""")
    s3 = storage()
    have = [b["Name"] for b in s3.list_buckets()["Buckets"]]
    for bucket in ("datasets", "traffic", "models", "mlflow"):
        if bucket not in have:
            s3.create_bucket(Bucket=bucket)
    s3.upload_file(str(out), "datasets", "triage.parquet")
    print(f"stored datasets/triage.parquet ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
