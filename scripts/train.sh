#!/usr/bin/env bash
# One command: train, evaluate and register a model version.
#   scripts/train.sh                                    first model
#   scripts/train.sh --train 0-3,8 --val 9 --holdout 10 --champion 1
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
set -a; source "$root/infra/local-services/.env"; set +a
export AWS_ACCESS_KEY_ID="$S3_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$S3_SECRET_KEY" AWS_DEFAULT_REGION=us-east-1
export MLFLOW_TRACKING_URI=http://localhost:5000 MLFLOW_S3_ENDPOINT_URL=http://localhost:8333
export PYTHONUTF8=1
cd "$root/models/triage"
exec uv run python train.py "$@"
