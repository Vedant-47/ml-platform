# 0004: Retraining is triggered by missed attacks, not by input drift alone

**Decision:** retrain when recall on analyst-labelled samples falls well below what the model achieved when it was approved. Evidently's drift score is reported as an early warning only.

**Why:** measured against validation traffic (hours 4-5), Evidently's share of drifted features was:

| Hour | New attack present | Share of features drifted (5,000 records) |
|---|---|---|
| 6 | no | 0.36 |
| 7 | no | 0.25 |
| 8 | yes | 0.36 |
| 9 | yes | 0.33 |
| 10 | yes | 0.19 |
| 11 | yes | 0.33 |

No threshold separates these. Jensen-Shannon distance on single categories and a domain classifier did not separate them cleanly either: "Generic" attacks look like ordinary DNS traffic. Recall does separate them: about 0.92 before the new attack and 0.29 after it.

**Trade-off:** this needs labels. The replay simulates analysts labelling a random share of alerts, which a real team would have to do.
