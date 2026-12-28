# 0007: Canary releases, with Traefik splitting traffic

**Decision:** new models get 5% of requests, then 25%, then all of them. Traefik does the split and Argo Rollouts moves the weights.

**Why canary and not blue-green:** a model can be healthy as a program and still give bad answers. That only shows on real traffic, so a small share of real traffic has to reach it before everyone does.

**Why Traefik:** Argo Rollouts supports it directly, and it can send exactly 5% with only one pod per version. Without a traffic router, 5% would need about 20 pods.

**Trade-off:** checks need enough labelled attacks in the canary's small share, so each step has to wait for data.
