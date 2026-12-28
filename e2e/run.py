"""Runs the whole story on a fresh cluster and measures it. Used by .github/workflows/e2e.yml.

1. heal      replay traffic, a new attack type appears, the platform repairs itself
2. rollback  release a deliberately bad model, it must be rolled back
3. load      50 requests a second for a minute
4. drills    kill the live pod; try to run images that break the rules
"""
import json
import math
import os
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

RESULTS = Path("e2e-results")
START = time.time()
out: dict = {"timeline": [], "samples": []}


def sh(*args: str, check: bool = True, stdin: str | None = None) -> str:
    r = subprocess.run(args, capture_output=True, text=True, input=stdin, timeout=600,
                       check=False)
    if check and r.returncode:
        raise RuntimeError(f"{' '.join(args)[:200]}\n{r.stderr[-1500:]}")
    return r.stdout.strip() if check else (r.stdout + r.stderr).strip()


def k(*args: str, **kw) -> str:
    return sh("kubectl", *args, **kw)


def say(text: str) -> None:
    line = f"{(time.time() - START) / 60:5.1f} min  {text}"
    out["timeline"].append(line)
    print(line, flush=True)


def prom(expr: str) -> float | None:
    path = ("/api/v1/namespaces/monitoring/services/prometheus-server:80/proxy/api/v1/query?"
            + urllib.parse.urlencode({"query": expr}))
    try:
        result = json.loads(k("get", "--raw", path))["data"]["result"]
        value = float(result[0]["value"][1]) if result else None
    except (RuntimeError, ValueError, KeyError):
        return None
    return None if value is None or math.isnan(value) else value


def recall(version: str) -> float | None:
    f = 'triage_feedback_total{{model_version="{0}",truth="attack"{1}}}[1m]'
    good = f.format(version, ',verdict="likely_real"')
    return prom(f"sum(increase({good})) / sum(increase({f.format(version, '')}))")


def phase(r: dict) -> str:
    """Healthy only when the newest version is fully live and the controller has seen it."""
    s = r.get("status", {})
    live = (str(s.get("observedGeneration")) == str(r["metadata"]["generation"])
            and s.get("stableRS") and s.get("stableRS") == s.get("currentPodHash")
            and s.get("availableReplicas", 0) >= r["spec"].get("replicas", 1)
            and not s.get("abort"))
    return "Healthy" if live else s.get("phase") or "Unknown"


def rollout() -> dict:
    r = json.loads(k("-n", "triage", "get", "rollout", "triage", "-o", "json"))
    s = r.get("status", {})
    env = r["spec"]["template"]["spec"]["containers"][0]["env"]
    weights = s.get("canary", {}).get("weights", {}).get("canary", {})
    return {"wanted": next(e["value"] for e in env if e["name"] == "MODEL_VERSION"),
            "phase": phase(r), "message": s.get("message", ""), "abort": s.get("abort", False),
            "stable": s.get("stableRS"), "current": s.get("currentPodHash"),
            "weight": weights.get("weight", 0)}


def wait(what: str, test, minutes: float, every: float = 10):
    end = time.time() + minutes * 60
    while time.time() < end:
        try:
            value = test()
        except (RuntimeError, StopIteration, KeyError):
            value = None
        if value:
            return value
        time.sleep(every)
    raise TimeoutError(what)


def submit(template: str, **params) -> str:
    body = {"apiVersion": "argoproj.io/v1alpha1", "kind": "Workflow",
            "metadata": {"generateName": f"{template}-", "namespace": "triage"},
            "spec": {"workflowTemplateRef": {"name": template}, "arguments": {
                "parameters": [{"name": n.replace("_", "-"), "value": str(v)} for n, v in params.items()]}}}
    return k("create", "-f", "-", "-o", "name", stdin=json.dumps(body))


def commit_version(version: str, reason: str) -> None:
    branch = os.environ["DEMO_BRANCH"]
    sh("git", "fetch", "-q", "origin", branch)
    sh("git", "checkout", "-q", "-B", branch, f"origin/{branch}")
    Path("clusters/local/triage/model-version.env").write_text(f"MODEL_VERSION={version}\n")
    sh("git", "commit", "-qam", reason)
    sh("git", "push", "-q", "origin", branch)


def ready() -> None:
    """Every part must be up before the story starts."""
    shown = 0.0

    def up():
        nonlocal shown
        if time.time() - shown > 30:
            shown = time.time()
            status = k("-n", "triage", "get", "rollout", "triage", "-o", "jsonpath={.status}", check=False)
            say(f"waiting, rollout is: {status[:400]}")
        k("-n", "triage", "get", "cronworkflow", "self-heal")
        k("-n", "monitoring", "rollout", "status", "deploy/prometheus-server", "--timeout=5s")
        return rollout()["phase"] == "Healthy" and prom("up") is not None

    wait("the platform to start", up, 8)
    say("platform is up")


def heal() -> None:
    say("replay started: normal traffic, model v1")
    submit("replay", start=6, seconds_per_hour=120, rate=8)
    marks: dict = {}
    last_hour = None

    def healed():
        r, hour = rollout(), prom("max(replay_hour)")
        v1, v2 = recall("1"), recall("2")
        out["samples"].append({"t": round(time.time() - START), "hour": hour, "recall_v1": v1,
                               "recall_v2": v2, "canary_weight": r["weight"],
                               "drift_share": prom("triage_drift_share"),
                               "degraded": prom("triage_degraded")})
        nonlocal last_hour
        if hour != last_hour:
            say(f"replaying hour {hour}: v1 catches {v1 if v1 is None else round(v1, 2)}")
            last_hour = hour
        now = time.time()
        if hour and hour >= 8 and "attack" not in marks:
            marks["attack"] = now
            say("NEW ATTACK TYPE APPEARS")
        if "attack" in marks and prom("triage_degraded") == 1 and "detected" not in marks:
            marks["detected"] = now
            say("monitor: model is degraded")
        if r["wanted"] == "2" and "released" not in marks:
            marks["released"] = now
            say("loop retrained, gate passed, v2 committed to git and picked up by ArgoCD")
        if r["wanted"] == "2" and r["abort"]:
            raise SystemExit("v2 was rolled back, so the platform did not heal")
        if r["weight"] and marks.get("weight") != r["weight"]:
            marks["weight"] = r["weight"]
            say(f"canary: v2 gets {r['weight']}% of traffic")
        return r["wanted"] == "2" and r["phase"] == "Healthy" and v2 is not None and v2 > 0.8

    wait("the platform to heal itself", healed, 35)
    time.sleep(75)
    worst = min(s["recall_v1"] for s in out["samples"] if s["recall_v1"] is not None)
    out["heal"] = {
        "recall_before_attack": next(s["recall_v1"] for s in out["samples"] if s["recall_v1"]),
        "recall_at_worst": worst, "recall_after_healing": recall("2"),
        "false_alarms_after": prom(
            'sum(increase(triage_feedback_total{model_version="2",truth="normal",verdict="likely_real"}[1m]))'
            ' / sum(increase(triage_feedback_total{model_version="2",truth="normal"}[1m]))'),
        "minutes_to_detect": (marks["detected"] - marks["attack"]) / 60,
        "minutes_attack_to_healed": (time.time() - 75 - marks["attack"]) / 60}
    say(f"HEALED: v2 is live and catches {out['heal']['recall_after_healing']:.0%}")


def rollback() -> None:
    sys.path.insert(0, "models/triage")
    from train import load_bundle, save_bundle

    good = rollout()["stable"]
    save_bundle(99, {**load_bundle(2), "threshold": 0.9999999})  # misses nearly everything
    commit_version("99", "Release a deliberately bad model (rollback test)")
    begin = time.time()
    say("bad model v99 committed to git")
    wait("ArgoCD to pick up v99", lambda: rollout()["wanted"] == "99", 5)
    r = wait("the rollback", lambda: (x := rollout())["abort"] and x, 10)
    ok = r["stable"] == good and r["weight"] == 0
    most = prom('max_over_time((sum(rate(triage_predictions_total{model_version="99"}[1m]))'
                ' / sum(rate(triage_predictions_total[1m])))[10m:15s])')
    out["rollback"] = {"rolled_back": ok, "minutes": (time.time() - begin) / 60,
                       "most_traffic_share_seen_by_bad_model": most, "message": r["message"]}
    say(f"bad model rolled back by itself: {ok}")
    commit_version("2", "Return git to the healthy model")
    wait("git and cluster to agree on v2",
         lambda: (x := rollout())["wanted"] == "2" and x["phase"] == "Healthy", 10)


def load() -> None:
    k("-n", "default", "create", "configmap", "k6", "--from-file=e2e/loadtest.js")
    pod = {"apiVersion": "v1", "kind": "Pod", "metadata": {"name": "k6", "namespace": "default"},
           "spec": {"restartPolicy": "Never", "volumes": [{"name": "s", "configMap": {"name": "k6"}}],
                    "containers": [{"name": "k6", "image": "grafana/k6:2.4.0",
                                    "args": ["run", "--quiet", "/s/loadtest.js"],
                                    "volumeMounts": [{"name": "s", "mountPath": "/s"}]}]}}
    k("create", "-f", "-", stdin=json.dumps(pod))
    wait("the load test", lambda: k("get", "pod", "k6", "-o", "jsonpath={.status.phase}") in
         ("Succeeded", "Failed"), 5, 5)
    line = next(x for x in k("logs", "k6").splitlines() if x.startswith("RESULT "))
    out["load"] = json.loads(line[7:])
    say(f"load test: {out['load']}")


def drills() -> None:
    old = k("-n", "triage", "get", "pods", "-l", "app=triage", "-o", "jsonpath={.items[0].metadata.name}")
    begin = time.time()
    k("-n", "triage", "delete", "pod", old, "--wait=false")

    def back():
        pods = json.loads(k("-n", "triage", "get", "pods", "-l", "app=triage", "-o", "json"))["items"]
        return any(p["metadata"]["name"] != old and any(
            c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", []))
            for p in pods)

    wait("a new pod", back, 5, 1)
    out["drills"] = {"seconds_to_recover_from_killed_pod": round(time.time() - begin, 1)}
    say(f"killed the live pod: replaced in {out['drills']['seconds_to_recover_from_killed_pod']} s")

    limits = '{"spec":{"containers":[{"name":"x","image":"%s","resources":{"limits":{"memory":"64Mi"}}}]}}'
    ci_image = k("-n", "triage", "get", "rollout", "triage", "-o",
                 "jsonpath={.spec.template.spec.containers[0].image}")
    cases = {
        "unsigned_image_blocked": ("ghcr.io/vedant-47/triage-serving:unsigned-test", True, True),
        "latest_tag_blocked": ("busybox:latest", True, True),
        "no_memory_limit_blocked": ("busybox:1.37", False, True),
        "signed_image_allowed": (ci_image, True, False),
    }
    for name, (image, limit, blocked) in cases.items():
        extra = [f"--overrides={limits % image}"] if limit else []
        answer = k("-n", "triage", "run", "x", f"--image={image}", "--restart=Never",
                   "--dry-run=server", *extra, check=False)
        denied = "denied" in answer.lower() or "error" in answer.lower()
        out["drills"][name] = denied == blocked
        out["drills"][name + "_reply"] = answer[-300:]
        say(f"{name}: {denied == blocked}")


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    failed = []
    for step in (ready, heal, rollback, load, drills):
        try:
            step()
        except (Exception, SystemExit) as e:  # noqa: BLE001 - record it and keep testing
            failed.append(step.__name__)
            say(f"FAILED {step.__name__}: {type(e).__name__}: {str(e)[:600]}")
            if step in (ready, heal):
                break
    checks = {**out.get("drills", {}), "rolled_back": out.get("rollback", {}).get("rolled_back")}
    failed += [n for n, v in checks.items() if v is False]
    out["failed"] = failed
    (RESULTS / "results.json").write_text(json.dumps(out, indent=1))
    sys.exit(f"failed: {failed}" if failed else 0)


if __name__ == "__main__":
    main()
