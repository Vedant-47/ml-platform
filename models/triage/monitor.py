"""One check of the self-healing loop: is the live model still catching attacks?

Reads recall from Prometheus and recent traffic from storage, publishes a drift score,
and decides whether to retrain. Writes "retrain" or "wait" to --decision.
"""
import argparse
import io
import json
import os
import time
import urllib.parse
import urllib.request

import numpy as np

MIN_LABELLED_ATTACKS = 100
RECALL_DROP = 0.15
# The retrain needs labelled hours 8, 9 and 10, so it waits until hour 11 has begun.
LABELS_READY_HOUR = 11


def query(expr: str) -> float | None:
    url = os.environ["PROMETHEUS_URL"] + "/api/v1/query?" + urllib.parse.urlencode({"query": expr})
    with urllib.request.urlopen(url, timeout=10) as r:
        result = json.load(r)["data"]["result"]
    value = float(result[0]["value"][1]) if result else None
    return None if value is None or np.isnan(value) else value


def feedback(version: str, truth: str, verdict: str = "", window: str = "3m") -> str:
    extra = f',verdict="{verdict}"' if verdict else ""
    return (f'sum(increase(triage_feedback_total{{model_version="{version}",'
            f'truth="{truth}"{extra}}}[{window}]))')


def decide(recall: float | None, attacks: float, approved: float, hour: float) -> tuple[str, str]:
    if recall is None or attacks < MIN_LABELLED_ATTACKS:
        return "wait", "not enough labelled attacks yet"
    if recall >= approved - RECALL_DROP:
        return "wait", f"healthy: recall {recall:.2f}, approved at {approved:.2f}"
    if hour < LABELS_READY_HOUR:
        return "wait", f"DEGRADED: recall {recall:.2f}; waiting for enough labelled data"
    return "retrain", f"DEGRADED: recall {recall:.2f}, approved at {approved:.2f}"


def newest_version() -> int:
    """Stops the loop retraining again while its last fix is still rolling out."""
    import mlflow

    versions = mlflow.MlflowClient().search_model_versions("name='triage'")
    return max((int(v.version) for v in versions), default=0)


def recent_traffic(s3, version: str, seconds: int = 180, rows: int = 5000):
    since = f"traffic/{int(time.time()) - seconds}"
    pages = s3.get_paginator("list_objects_v2").paginate(
        Bucket="traffic", Prefix="traffic/", StartAfter=since
    )
    keys = [o["Key"] for p in pages for o in p.get("Contents", []) if f"-v{version}-" in o["Key"]]
    X, scores, n = [], [], 0
    for key in reversed(keys):
        body = s3.get_object(Bucket="traffic", Key=key)["Body"].read()
        batch = np.load(io.BytesIO(body), allow_pickle=False)
        X.append(batch["X"])
        scores.append(batch["scores"])
        n += len(batch["scores"])
        if n >= rows:
            break
    return (np.concatenate(X), np.concatenate(scores)) if X else (None, None)


def push(metrics: dict[str, float]) -> None:
    body = "".join(f"{k} {v}\n" for k, v in metrics.items()).encode()
    url = os.environ["PUSHGATEWAY_URL"] + "/metrics/job/triage-monitor"
    urllib.request.urlopen(urllib.request.Request(url, body, method="PUT"), timeout=10).close()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--version", required=True)
    p.add_argument("--decision", default="/tmp/decision")
    a = p.parse_args()

    from drift import drift_share
    from train import load_bundle, storage

    bundle = load_bundle(a.version)
    approved = bundle["approved_recall"]
    attacks = query(feedback(a.version, "attack")) or 0.0
    caught = query(feedback(a.version, "attack", "likely_real")) or 0.0
    recall = caught / attacks if attacks else None
    hour = query("max(replay_hour)") or 0
    decision, reason = decide(recall, attacks, approved, hour)

    if decision == "retrain" and newest_version() > int(a.version):
        decision, reason = "wait", reason + "; a newer version is already registered"

    metrics = {"triage_monitor_last_run_seconds": time.time(), "triage_approved_recall": approved}
    if recall is not None:
        metrics["triage_live_recall"] = recall
    X, scores = recent_traffic(storage(), a.version)
    if X is not None and len(X) >= 500:
        d = drift_share(bundle["reference"], X[:5000], bundle["reference_scores"], scores[:5000])
        metrics.update(triage_drift_share=d["share"], triage_score_shift=d["score_shift"])
        print("drift:", json.dumps(d))
    metrics["triage_degraded"] = float("DEGRADED" in reason)
    push(metrics)
    print(f"v{a.version} hour {hour:.0f}: {decision} ({reason})")
    with open(a.decision, "w") as f:
        f.write(decision)


if __name__ == "__main__":
    main()
