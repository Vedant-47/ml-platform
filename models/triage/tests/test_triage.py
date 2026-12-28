import duckdb
import numpy as np
import pytest

import data
from features import CATEGORIES, FEATURES, NUMERIC, encode
from train import gate, pick_threshold


@pytest.fixture
def parquet(tmp_path):
    """Made-up records in the real file's shape, so tests need no download."""
    path = tmp_path / "t.parquet"
    numeric = ", ".join(f'(i % 7 + {n})::double as "{c}"' for n, c in enumerate(NUMERIC))
    duckdb.execute(f"""copy (
        select {numeric},
          case i % 4 when 0 then 'tcp' when 1 then 'udp' when 2 then 'zzz' else null end as proto,
          case i % 2 when 0 then 'FIN' else 'CON' end as state,
          case i % 3 when 0 then '-' else ' dns ' end as service,
          'a' || i as srcip, i as sport, 'b' as dstip, 53 as dsport,
          ({data.HOUR_ZERO} + (i % 12) * 3600)::uinteger as "Stime",
          (i % 5 = 0)::tinyint as "Label",
          case when i % 5 <> 0 then 'Normal' when i % 10 = 0 then 'Generic'
               else 'Backdoors' end as attack_cat
        from range(6000) r(i)) to '{path.as_posix()}' (format parquet)""")
    return path


def test_training_and_serving_encode_the_same_way(parquet):
    w = data.load([9], parquet, sample=1.0)
    con = duckdb.connect()
    cur = con.execute(f"""select * from read_parquet('{parquet.as_posix()}')
        where ("Stime" - {data.HOUR_ZERO}) // 3600 = 9
        order by hash(srcip, sport, dstip, dsport, "Stime", dur), sbytes, dbytes""")
    names = [d[0] for d in cur.description]
    records = [dict(zip(names, row)) for row in cur.fetchall()]
    np.testing.assert_allclose(encode(records), w.X)


def test_new_attack_is_hidden_until_its_hour(parquet):
    assert "Generic" not in data.load([6, 7], parquet, 1.0).attack
    assert "Generic" in data.load([8], parquet, 1.0).attack
    assert "Backdoors" not in data.load([7, 9], parquet, 1.0).attack


def test_bad_input_does_not_break_encoding():
    x = encode([{}, {"dur": "abc", "sbytes": None, "proto": "new", "Sload": float("inf")}])
    assert x.shape == (2, len(FEATURES)) and np.isfinite(x).all()
    assert (x[:, len(NUMERIC):] == -1).all() and len(CATEGORIES) == 3


def test_parse_hours():
    assert data.parse_hours("0-3,8") == [0, 1, 2, 3, 8]


def test_threshold_flags_about_one_percent():
    scores = np.linspace(0, 1, 10001)
    t = pick_threshold(scores, np.zeros(10001))
    assert (scores > t).mean() == pytest.approx(0.01, abs=1e-3)


@pytest.mark.parametrize("new,old,ok", [
    ({"recall": .9, "false_alarm_rate": .01}, None, True),
    ({"recall": .9, "false_alarm_rate": .05}, None, False),
    ({"recall": .9, "false_alarm_rate": .01}, {"recall": .3, "false_alarm_rate": .01}, True),
    ({"recall": .3, "false_alarm_rate": .01}, {"recall": .3, "false_alarm_rate": .01}, False),
    ({"recall": .9, "false_alarm_rate": .025}, {"recall": .3, "false_alarm_rate": .01}, False),
])
def test_gate(new, old, ok):
    assert gate(new, old)[0] is ok
