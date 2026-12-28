"""The triage model as a web API.

POST /predict {"alerts": [{...}, ...]} -> {"model_version": "1", "results": [...]}

MODEL_VERSION picks the version, and is set in git (clusters/local/triage).
"""
import io
import os
import queue
import threading
import time
import uuid

import bentoml
import joblib
import numpy as np
from prometheus_client import Counter, Histogram

from features import FEATURES, encode

VERSION = os.environ.get("MODEL_VERSION", "dev")
MAX_ALERTS = 1000

PREDICTIONS = Counter("triage_predictions_total", "Alerts scored", ["model_version", "verdict"])
SCORES = Histogram(
    "triage_score", "Model scores", ["model_version"], buckets=[i / 10 for i in range(1, 11)]
)
DROPPED = Counter("triage_log_dropped_total", "Batches not logged for drift checks")


def s3_client():
    import boto3

    return boto3.client("s3", endpoint_url=os.environ["MLFLOW_S3_ENDPOINT_URL"])


def load_bundle() -> dict:
    path = os.environ.get("MODEL_PATH")
    if path:
        return joblib.load(path)
    body = s3_client().get_object(Bucket="models", Key=f"triage/{VERSION}/model.joblib")["Body"]
    return joblib.load(io.BytesIO(body.read()))


class TrafficLog:
    """Saves inputs and scores for drift checks, without slowing down answers."""

    def __init__(self, flush_rows: int = 2000, flush_seconds: float = 10) -> None:
        self.queue: queue.Queue = queue.Queue(maxsize=200)
        self.flush_rows, self.flush_seconds = flush_rows, flush_seconds
        threading.Thread(target=self._run, daemon=True).start()

    def add(self, X: np.ndarray, scores: np.ndarray) -> None:
        try:
            self.queue.put_nowait((X, scores))
        except queue.Full:
            DROPPED.inc()

    def _run(self) -> None:
        s3, batch, rows, last = None, [], 0, time.time()
        while True:
            try:
                item = self.queue.get(timeout=1)
                batch.append(item)
                rows += len(item[1])
            except queue.Empty:
                pass
            if not batch or (rows < self.flush_rows and time.time() - last < self.flush_seconds):
                continue
            try:
                s3 = s3 or s3_client()
                buffer = io.BytesIO()
                np.savez_compressed(
                    buffer,
                    X=np.concatenate([b[0] for b in batch]),
                    scores=np.concatenate([b[1] for b in batch]),
                )
                key = f"traffic/{int(time.time())}-v{VERSION}-{uuid.uuid4().hex[:8]}.npz"
                s3.put_object(Bucket="traffic", Key=key, Body=buffer.getvalue())
            except Exception as e:  # noqa: BLE001 - logging must never take the service down
                DROPPED.inc(len(batch))
                print("traffic log failed:", type(e).__name__, flush=True)
            batch, rows, last = [], 0, time.time()


@bentoml.service(name="triage", workers=1, traffic={"timeout": 10})
class Triage:
    def __init__(self) -> None:
        bundle = load_bundle()
        if bundle["features"] != FEATURES:
            raise RuntimeError("this model was trained on different features than this service uses")
        self.model, self.threshold = bundle["model"], bundle["threshold"]
        self.log = TrafficLog() if os.environ.get("LOG_TRAFFIC") == "true" else None

    @bentoml.api
    def predict(self, alerts: list[dict]) -> dict:
        if not 1 <= len(alerts) <= MAX_ALERTS:
            raise bentoml.exceptions.InvalidArgument(f"send between 1 and {MAX_ALERTS} alerts")
        X = encode(alerts)
        scores = self.model.predict_proba(X)[:, 1]
        real = scores > self.threshold
        PREDICTIONS.labels(VERSION, "likely_real").inc(int(real.sum()))
        PREDICTIONS.labels(VERSION, "likely_noise").inc(int((~real).sum()))
        for s in scores:
            SCORES.labels(VERSION).observe(s)
        if self.log:
            self.log.add(X, scores)
        return {
            "model_version": VERSION,
            "results": [
                {"verdict": "likely real" if r else "likely noise", "score": round(float(s), 4)}
                for r, s in zip(real, scores)
            ],
        }
