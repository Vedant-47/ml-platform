# 0001: SeaweedFS instead of MinIO

**Decision:** use SeaweedFS for local S3-compatible storage.

**Why:** the plan named MinIO, but its repository is archived and marked "no longer maintained", and its container image could not be pulled anonymously from Docker Hub or Quay on 2026-12-28. SeaweedFS is open source, runs locally for free, and exposes an S3 API, so code using boto3 or MLflow only needs a different endpoint URL.

**Trade-off:** fewer tutorials than MinIO, and no matching admin console.
