"""Compare recent traffic with the data the live model was validated on, using Evidently."""
import warnings

import numpy as np
import pandas as pd

from features import FEATURES

# A feature counts as drifted when its Wasserstein (numbers) or Jensen-Shannon
# (categories) distance from the reference is above this.
FEATURE_THRESHOLD = 0.1


def drift_share(
    reference: np.ndarray, current: np.ndarray, reference_scores=None, current_scores=None
) -> dict:
    """Share of features that drifted, plus how much the model's scores moved."""
    from evidently import DataDefinition, Dataset, Report
    from evidently.presets import DataDriftPreset

    categorical = ["proto", "state", "service"]
    definition = DataDefinition(
        numerical_columns=[f for f in FEATURES if f not in categorical],
        categorical_columns=categorical,
    )

    def dataset(X: np.ndarray) -> Dataset:
        frame = pd.DataFrame(X.astype(np.float64), columns=FEATURES)
        frame[categorical] = frame[categorical].astype(int).astype(str)
        return Dataset.from_pandas(frame, data_definition=definition)

    report = Report([DataDriftPreset(
        num_method="wasserstein", cat_method="jensenshannon",
        num_threshold=FEATURE_THRESHOLD, cat_threshold=FEATURE_THRESHOLD,
    )])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        metrics = report.run(dataset(current), dataset(reference)).dict()["metrics"]
    distances = {}
    share = None
    for m in metrics:
        if isinstance(m["value"], dict) and "share" in m["value"]:
            share = float(m["value"]["share"])
        else:
            distances[m["config"]["column"]] = float(m["value"])
    top = sorted(distances, key=distances.get, reverse=True)[:5]
    result = {"share": share, "top": {k: round(distances[k], 3) for k in top}}
    if reference_scores is not None:
        result["score_shift"] = abs(float(np.mean(current_scores) - np.mean(reference_scores)))
    return result
