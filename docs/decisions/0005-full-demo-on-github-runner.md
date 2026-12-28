# 0005: The full demo runs on a GitHub machine

**Decision:** run the complete platform end to end in a GitHub Actions job (`.github/workflows/e2e.yml`), on a fresh cluster each time.

**Why:** on the 8 GB laptop, the cluster with all apps spent over half its time waiting for memory (measured 2026-12-28) and its API stopped answering. GitHub's machines for public repos are free and have 16 GB.

**Trade-off:** each run starts from nothing, so there is no long-lived cluster to look at. Every run saves its results, logs and a dashboard picture instead. The laptop can still run parts of the platform.
