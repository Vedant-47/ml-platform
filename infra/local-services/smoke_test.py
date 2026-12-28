"""Create the MLflow bucket if needed, log a run, and check its file reaches storage.

Run: docker compose exec -T mlflow python - < smoke_test.py
"""
import os

import boto3
import mlflow

s3 = boto3.client("s3", endpoint_url=os.environ["MLFLOW_S3_ENDPOINT_URL"])
if "mlflow" not in [b["Name"] for b in s3.list_buckets()["Buckets"]]:
    s3.create_bucket(Bucket="mlflow")

mlflow.set_tracking_uri("http://localhost:5000")
mlflow.set_experiment("smoke-test")
with mlflow.start_run() as run:
    mlflow.log_metric("ok", 1)
    mlflow.log_text("hello", "hello.txt")

keys = [o["Key"] for o in s3.list_objects_v2(Bucket="mlflow").get("Contents", [])]
match = [k for k in keys if run.info.run_id in k and k.endswith("hello.txt")]
assert match, f"artifact not found in storage: {keys}"
body = s3.get_object(Bucket="mlflow", Key=match[0])["Body"].read()
assert body == b"hello", body
print("PASS: run logged and artifact stored at", match[0])
