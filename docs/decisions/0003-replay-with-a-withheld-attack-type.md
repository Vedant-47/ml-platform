# 0003: The time replay withholds one attack type from the first model

**Decision:** train model v1 on UNSW-NB15 records with the "Generic" attack type removed, then let that type appear during the replay.

**Why:** the plan assumed new attack types appear later in the data. They do not: every type is present on both capture days (22-23 January and 18 February 2015). In a first experiment on a 40% sample, tested on the last hours of 18 February:

| Training data | Attacks caught | Generic attacks caught | False alarms |
|---|---|---|---|
| January, all types | 99.8% | 100% | 2.9% |
| Early 18 February, all types | 98% | 100% | 1.0% |
| Early 18 February, without Generic | 29% | 3% | 1.0% |

The last two rows leave out the TTL features (`sttl`, `dttl`, `ct_state_ttl`). Alert thresholds were set for about 1% false alarms on earlier data.

**Trade-off:** the traffic is real research data, but the arrival of a new attack type is staged. Any write-up must say so.

**Limits:** exploratory numbers from one run. Many records are near-duplicates, which makes scores look better than they would on a live network.
