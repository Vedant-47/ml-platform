# ml-platform

A small self-healing ML platform that runs on a laptop: models are trained, deployed through git, monitored, and automatically retrained or rolled back.

**Status:** Phase 0 (foundations) works: a git push changes the cluster. In the first test the change arrived 84 seconds after the push, with ArgoCD checking git every 60 seconds.

| Folder | Purpose |
|---|---|
| `clusters/local/` | ArgoCD apps |
| `infra/` | Helm values and local services |
| `pipelines/` | Argo Workflows |
| `models/triage/` | Alert-triage model training code |
| `serving/` | Model serving |
| `monitoring/` | Dashboards |
| `docs/decisions/` | Why each tool was chosen |

## Running it locally

On 8 GB of RAM, run the cluster or the local services, not both.

```powershell
# First time only
k3d cluster create --config infra/cluster/k3d.yaml
helm repo add argo https://argoproj.github.io/argo-helm
helm upgrade --install argocd argo/argo-cd --version 10.20.14 -n argocd --create-namespace -f infra/argocd/values.yaml
kubectl apply -f clusters/local/hello-app.yaml

# Daily use
k3d cluster start ml-platform
k3d cluster stop ml-platform
```

ArgoCD dashboard: `kubectl -n argocd port-forward svc/argocd-server 8080:443`, then open https://localhost:8080.

Storage and MLflow: see [infra/local-services](infra/local-services/README.md).
