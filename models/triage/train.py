"""Train, evaluate, gate and register the triage model.

    python train.py                                                  # first model (v1)
    python train.py --train 0-3,8 --val 9 --holdout 10 --champion 1  # retrain and compare
"""
import argparse
import io
import json
import os
import sys

import boto3
import joblib
import mlflow
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score

import data
from features import FEATURES

MODEL_NAME = "triage"
MODEL_BUCKET = "models"
TARGET_FPR = 0.01


def pick_threshold(scores: np.ndarray, y: np.ndarray) -> float:
    """The score that flags about 1% of normal traffic."""
    return float(np.quantile(scores[y == 0], 1 - TARGET_FPR))


def evaluate(model, threshold: float, window: data.Window) -> dict[str, float]:
    scores = model.predict_proba(window.X)[:, 1]
    flagged = scores > threshold
    attacks = window.y == 1
    result = {
        "recall": float(flagged[attacks].mean()),
        "false_alarm_rate": float(flagged[~attacks].mean()),
        "average_precision": float(average_precision_score(window.y, scores)),
    }
    for kind in np.unique(window.attack[attacks]):
        result[f"recall_{kind}"] = float(flagged[window.attack == kind].mean())
    return result


def gate(new: dict[str, float], old: dict[str, float] | None) -> tuple[bool, str]:
    """Only a model that is clearly safe and better may go forward."""
    if new["false_alarm_rate"] > 0.03:
        return False, f"false alarm rate {new['false_alarm_rate']:.3f} is above 0.03"
    if old is None:
        return True, "first model, no champion to beat"
    if new["recall"] < old["recall"] + 0.01:
        return False, f"recall {new['recall']:.3f} does not beat champion {old['recall']:.3f}"
    if new["false_alarm_rate"] > max(old["false_alarm_rate"] * 1.5, 0.015):
        return False, "false alarms rose too much compared with the champion"
    return True, f"recall {old['recall']:.3f} -> {new['recall']:.3f}"


def storage():
    return boto3.client("s3", endpoint_url=os.environ["MLFLOW_S3_ENDPOINT_URL"])


def load_bundle(version: int | str) -> dict:
    """Our own bucket only: joblib files can run code, so never load one from elsewhere."""
    body = storage().get_object(Bucket=MODEL_BUCKET, Key=f"{MODEL_NAME}/{version}/model.joblib")
    return joblib.load(io.BytesIO(body["Body"].read()))


def save_bundle(version: int | str, bundle: dict) -> None:
    s3 = storage()
    if MODEL_BUCKET not in [b["Name"] for b in s3.list_buckets()["Buckets"]]:
        s3.create_bucket(Bucket=MODEL_BUCKET)
    buffer = io.BytesIO()
    joblib.dump(bundle, buffer, compress=3)
    s3.put_object(
        Bucket=MODEL_BUCKET, Key=f"{MODEL_NAME}/{version}/model.joblib", Body=buffer.getvalue()
    )


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--train", default="0-3")
    p.add_argument("--val", default="4-5", help="hours used to set the alert threshold")
    p.add_argument("--holdout", default="6-7", help="hours used only for the final check")
    p.add_argument("--champion", help="version to beat")
    p.add_argument("--sample", type=float, default=0.4)
    p.add_argument("--data", default=str(data.DATA))
    p.add_argument("--no-register", action="store_true", help="evaluate only")
    p.add_argument("--output", help="write the result as JSON here")
    a = p.parse_args()
    hours = {n: data.parse_hours(getattr(a, n)) for n in ("train", "val", "holdout")}
    if not max(hours["train"]) < min(hours["val"]) <= max(hours["val"]) < min(hours["holdout"]):
        sys.exit("train, val and holdout hours must be in time order, so no future data leaks")

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    mlflow.set_experiment("triage")
    with mlflow.start_run() as run:
        mlflow.log_params({**{k: getattr(a, k) for k in hours}, "sample": a.sample,
                           "champion": a.champion, "features": len(FEATURES)})
        train = data.load(hours["train"], a.data, a.sample)
        model = HistGradientBoostingClassifier(max_iter=80, random_state=0)
        model.fit(train.X, train.y)
        val = data.load(hours["val"], a.data, a.sample)
        threshold = pick_threshold(model.predict_proba(val.X)[:, 1], val.y)
        # Reference sample for drift checks: what normal operation looked like
        pick = np.random.default_rng(0).choice(len(val.X), min(5000, len(val.X)), replace=False)
        bundle = {"model": model, "threshold": threshold, "features": FEATURES,
                  "reference": val.X[pick],
                  "reference_scores": model.predict_proba(val.X[pick])[:, 1],
                  "run_id": run.info.run_id}
        del train
        holdout = data.load(hours["holdout"], a.data, a.sample)
        new = evaluate(model, threshold, holdout)
        old = None
        if a.champion:
            champion = load_bundle(a.champion)
            old = evaluate(champion["model"], champion["threshold"], holdout)
            mlflow.log_metrics({f"champion_{k}": v for k, v in old.items()})
        mlflow.log_metrics({**new, "threshold": threshold})
        passed, reason = gate(new, old)
        mlflow.set_tags({"gate": "passed" if passed else "blocked", "gate_reason": reason})
        result = {"passed": passed, "reason": reason, "version": None, "metrics": new,
                  "champion_metrics": old, "run_id": run.info.run_id}
        if passed and not a.no_register:
            mlflow.log_dict({"threshold": threshold, "features": FEATURES}, "model/config.json")
            client = mlflow.MlflowClient()
            try:
                client.create_registered_model(MODEL_NAME)
            except mlflow.exceptions.MlflowException as e:
                if e.error_code != "RESOURCE_ALREADY_EXISTS":
                    raise
            version = client.create_model_version(
                MODEL_NAME, f"{run.info.artifact_uri}/model", run.info.run_id
            ).version
            save_bundle(version, {**bundle, "approved_recall": new["recall"]})
            client.set_registered_model_alias(MODEL_NAME, "candidate", version)
            result["version"] = int(version)
    print(json.dumps(result, indent=2))
    if a.output:
        with open(a.output, "w") as f:
            json.dump(result, f)


if __name__ == "__main__":
    main()
