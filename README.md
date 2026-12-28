# ml-platform

A small self-healing ML platform that runs on a laptop: models are trained, deployed through git, monitored, and automatically retrained or rolled back.

**Status:** Phase 0 (foundations) in progress.

| Folder | Purpose |
|---|---|
| `clusters/local/` | ArgoCD apps |
| `infra/` | Helm values and local services |
| `pipelines/` | Argo Workflows |
| `models/triage/` | Alert-triage model training code |
| `serving/` | Model serving |
| `monitoring/` | Dashboards |
| `docs/decisions/` | Why each tool was chosen |
