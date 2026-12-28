import http from "k6/http";
import { check } from "k6";
export const options = {
  scenarios: { steady: { executor: "constant-arrival-rate", rate: 50, timeUnit: "1s", duration: "60s", preAllocatedVUs: 20, maxVUs: 60 } },
};
const alert = { dur: 0.1, sbytes: 500, dbytes: 900, proto: "tcp", state: "FIN", service: "http", Spkts: 8, Dpkts: 8 };
export default function () {
  const r = http.post("http://traefik.traefik.svc/predict", JSON.stringify({ alerts: Array(10).fill(alert) }),
    { headers: { "Content-Type": "application/json", Host: "triage.local" } });
  check(r, { ok: (x) => x.status === 200 });
}
export function handleSummary(d) {
  const t = d.metrics.http_req_duration.values;
  return { stdout: "RESULT " + JSON.stringify({ requests_per_second: d.metrics.http_reqs.values.rate, p50_ms: t.med, p95_ms: t["p(95)"],
    failed_share: d.metrics.http_req_failed.values.rate, dropped: (d.metrics.dropped_iterations || { values: { count: 0 } }).values.count }) + "\n" };
}
