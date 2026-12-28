# 0002: Storage and MLflow run in Docker Compose for now

**Decision:** run storage and MLflow in Docker Compose, outside Kubernetes, until the laptop has 16 GB of RAM.

**Why:** on 8 GB, these two services left about 840 MB free (measured 2026-12-28), which is not enough to add a cluster. In Compose they can be stopped while the cluster runs.

**Trade-off:** ArgoCD does not manage these two services yet.
