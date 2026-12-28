# Runbook

All commands use the `triage` namespace. "The loop" is the `self-heal` CronWorkflow, which runs every 2 minutes.

## See what is live

```bash
kubectl -n triage get rollout triage
cat clusters/local/triage/model-version.env   # what git asks for
```

If a rollback happened, git still asks for the bad version while the cluster runs the old one. Fix git (see below).

## Roll back a model by hand

Change `MODEL_VERSION` in `clusters/local/triage/model-version.env` to the last good version, commit and push. Do not change the cluster directly: ArgoCD will put back what git says.

## A canary was rolled back

1. See which check failed: `kubectl -n triage get analysisrun`, then `describe` the failed one.
2. `catches-attacks` or `false-alarms` failed: the model is worse on current traffic. Set git back to the last good version.
3. `errors` failed: read the logs of the canary pod.
4. "Inconclusive" means there was not enough labelled traffic to judge.

## The model is degraded but nothing is released

1. `kubectl -n triage get workflows` shows the loop's recent runs.
2. Read the last run's logs. The gate says why it refused a new model.
3. The usual cause is too few labelled examples of the new attack. The loop tries again by itself.

## Stop the loop

```bash
kubectl -n triage patch cronworkflow self-heal --type merge -p '{"spec":{"suspend":true}}'
```

ArgoCD undoes this unless the change is also made in git.

## Pods are rejected

Kyverno rejects images our CI did not sign, images tagged `latest`, and containers without a memory limit. The rejection message says which rule. The rules are in `clusters/local/policies/`.

## Failure drills

The `e2e` workflow runs these every time: kill the live pod, release a deliberately bad model, and try to start pods that break the rules.
