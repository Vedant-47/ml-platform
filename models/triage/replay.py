"""Replays recorded traffic against the live service, and plays the part of the analysts.

Each recorded hour lasts --seconds-per-hour. Analysts "label" a random share of alerts; the
result is exposed as triage_feedback_total for dashboards, canary checks and the monitor.
"""
import argparse
import json
import math
import random
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import duckdb
from prometheus_client import Counter, Gauge, start_http_server

import data
from features import CATEGORIES, NUMERIC

FEEDBACK = Counter("triage_feedback", "Alerts labelled by analysts",
                   ["model_version", "truth", "verdict"])
REQUESTS = Counter("replay_requests", "Requests sent", ["outcome"])
HOUR = Gauge("replay_hour", "Recorded hour being replayed")


def records(hour: int, path: str, limit: int) -> list[tuple[dict, int]]:
    """Raw alerts in random but repeatable order, with the new attack hidden until its hour."""
    names = NUMERIC + list(CATEGORIES)
    cols = ", ".join(f'"{n}"' for n in names)
    con = duckdb.connect(config={"memory_limit": "200MB", "threads": 1})
    rows = con.execute(f"""
        select {cols}, "Label" from read_parquet('{path}')
        where ("Stime"::bigint - {data.HOUR_ZERO}) // 3600 = {int(hour)}
          and not (trim(attack_cat) = '{data.NEW_ATTACK}' and {int(hour)} < {data.NEW_ATTACK_HOUR})
        order by hash("Stime", dur, sport, srcip, sbytes) limit {int(limit)}""").fetchall()
    clean = [[None if isinstance(v, float) and math.isnan(v) else v for v in r] for r in rows]
    return [(dict(zip(names, r[:-1])), r[-1]) for r in clean]


def send(url: str, host: str, batch: list[tuple[dict, int]], label_share: float) -> None:
    body = json.dumps({"alerts": [a for a, _ in batch]}).encode()
    request = urllib.request.Request(
        url + "/predict", body, {"Content-Type": "application/json", "Host": host}
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as r:
            answer = json.load(r)
    except (OSError, ValueError):
        REQUESTS.labels("error").inc()
        return
    REQUESTS.labels("ok").inc()
    for (_, truth), result in zip(batch, answer["results"]):
        if random.random() < label_share:
            FEEDBACK.labels(answer["model_version"], "attack" if truth else "normal",
                            result["verdict"].replace(" ", "_")).inc()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url", required=True)
    p.add_argument("--host", default="triage.local")
    p.add_argument("--data", required=True)
    p.add_argument("--start", type=int, default=6)
    p.add_argument("--end", type=int, default=11, help="this hour repeats until stopped")
    p.add_argument("--seconds-per-hour", type=float, default=120)
    p.add_argument("--rate", type=float, default=4, help="requests per second")
    p.add_argument("--batch", type=int, default=25)
    p.add_argument("--label-share", type=float, default=0.5)
    a = p.parse_args()
    start_http_server(9000)
    with ThreadPoolExecutor(8) as pool:
        hour = a.start
        while True:
            HOUR.set(hour)
            print("replaying hour", hour, flush=True)
            total = int(a.rate * a.seconds_per_hour)
            rows = records(hour, a.data, total * a.batch)
            begin = time.monotonic()
            for i in range(total):
                batch = rows[i * a.batch % len(rows):][: a.batch]
                pool.submit(send, a.url, a.host, batch, a.label_share)
                time.sleep(max(0, begin + (i + 1) / a.rate - time.monotonic()))
            hour = min(hour + 1, a.end)


if __name__ == "__main__":
    main()
