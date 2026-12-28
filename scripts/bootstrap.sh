#!/usr/bin/env bash
# One-time cluster setup: secrets that must not be in git, then ArgoCD's root app.
# Safe to run again. Needs kubectl, gh (signed in) and ssh-keygen.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
repo=Vedant-47/ml-platform
k() { kubectl --context k3d-ml-platform "$@"; }
apply() { k apply -f - ; }
set -a; source "$root/infra/local-services/.env"; set +a

for ns in triage monitoring; do k create namespace $ns --dry-run=client -o yaml | apply; done
k -n triage create secret generic storage --dry-run=client -o yaml \
  --from-literal=AWS_ACCESS_KEY_ID="$S3_ACCESS_KEY" \
  --from-literal=AWS_SECRET_ACCESS_KEY="$S3_SECRET_KEY" | apply
if ! k -n monitoring get secret grafana-admin >/dev/null 2>&1; then
  k -n monitoring create secret generic grafana-admin --from-literal=user=admin \
    --from-literal=password="$(head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n')"
fi
# The loop commits model versions with a key that works for this one repo only
if ! k -n triage get secret deploy-key >/dev/null 2>&1; then
  tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
  ssh-keygen -q -t ed25519 -N "" -C self-healing-loop -f "$tmp/key"
  gh api meta --jq '.ssh_keys[] | "github.com " + .' > "$tmp/known_hosts"
  gh repo deploy-key add "$tmp/key.pub" -R "$repo" --title self-healing-loop --allow-write
  k -n triage create secret generic deploy-key \
    --from-file=key="$tmp/key" --from-file=known_hosts="$tmp/known_hosts"
fi
k apply -f "$root/infra/argocd/project.yaml" -f "$root/clusters/local/root.yaml"
