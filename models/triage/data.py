"""Load UNSW-NB15 windows for the replay scenario.

Hours count from the first full capture on 18 February 2015 (hour 0) to hour 12.
"Generic" attacks are withheld until NEW_ATTACK_HOUR, which stages the arrival of a
new attack type (see docs/decisions/0003).
"""
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np

from features import FEATURES, sql_select

DATA = Path(__file__).resolve().parents[2] / "data" / "unsw_nb15_raw.parquet"
HOUR_ZERO = 1424217600  # 2015-02-18 00:00 UTC
NEW_ATTACK = "Generic"
NEW_ATTACK_HOUR = 8


@dataclass
class Window:
    X: np.ndarray
    y: np.ndarray
    attack: np.ndarray


def load(hours: list[int], path: Path | str = DATA, sample: float = 0.4) -> Window:
    """Load whole hours. Sampling is by content, so the same rows are picked every time."""
    if not hours:
        raise ValueError("no hours given")
    con = duckdb.connect(config={"memory_limit": "700MB", "threads": 4})
    source = str(path).replace("'", "''")
    rows = con.execute(
        f"""
        select {sql_select()}, "Label"::tinyint as y,
               replace(trim(attack_cat), 'Backdoors', 'Backdoor') as attack
        from read_parquet('{source}')
        where ("Stime"::bigint - {HOUR_ZERO}) // 3600 in ({",".join(str(int(h)) for h in hours)})
          and "Stime"::bigint >= {HOUR_ZERO}
          and not (trim(attack_cat) = '{NEW_ATTACK}'
                   and ("Stime"::bigint - {HOUR_ZERO}) // 3600 < {NEW_ATTACK_HOUR})
          and hash(srcip, sport, dstip, dsport, "Stime", dur) % 1000 < {int(sample * 1000)}
        order by hash(srcip, sport, dstip, dsport, "Stime", dur), sbytes, dbytes
        """
    ).fetchnumpy()
    X = np.column_stack([np.asarray(rows.pop(n), dtype=np.float32) for n in FEATURES])
    return Window(X, np.asarray(rows["y"]), np.asarray(rows["attack"], dtype=object))


def parse_hours(text: str) -> list[int]:
    """'0-3,8' -> [0, 1, 2, 3, 8]"""
    hours: list[int] = []
    for part in text.split(","):
        first, _, last = part.partition("-")
        hours.extend(range(int(first), int(last or first) + 1))
    return hours
