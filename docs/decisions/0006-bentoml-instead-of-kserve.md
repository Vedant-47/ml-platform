# 0006: BentoML instead of KServe

**Decision:** serve the model with BentoML in an ordinary container.

**Why:** KServe adds its own controllers to the cluster, which costs memory this project does not have. One small model does not need its autoscaling or multi-model features. Argo Rollouts already does the canary.

**Trade-off:** no scale-to-zero. KServe is worth another look with several models or more memory.
