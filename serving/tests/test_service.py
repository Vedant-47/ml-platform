import re
import tomllib
from pathlib import Path

import joblib
import numpy as np
import pytest
from sklearn.ensemble import HistGradientBoostingClassifier

from features import FEATURES, encode

ROOT = Path(__file__).resolve().parents[2]
ATTACK = {"proto": "udp", "state": "INT", "service": "dns", "sbytes": 200}
NORMAL = {"proto": "tcp", "state": "FIN", "service": "-", "sbytes": 5000}


@pytest.fixture
def make(tmp_path, monkeypatch):
    def _make(features=FEATURES):
        X = encode([ATTACK, NORMAL] * 100)
        model = HistGradientBoostingClassifier(max_iter=5).fit(X, np.array([1, 0] * 100))
        path = tmp_path / "m.joblib"
        joblib.dump({"model": model, "threshold": 0.5, "features": features}, path)
        monkeypatch.setenv("MODEL_PATH", str(path))
        import service

        return service.Triage.inner()

    return _make


def test_predict(make):
    out = make().predict(alerts=[ATTACK, NORMAL, {}])
    assert [r["verdict"] for r in out["results"][:2]] == ["likely real", "likely noise"]
    assert len(out["results"]) == 3


def test_size_limits(make):
    s = make()
    for bad in ([], [{}] * 1001):
        with pytest.raises(Exception, match="between 1 and"):
            s.predict(alerts=bad)


def test_refuses_model_with_other_features(make):
    with pytest.raises(RuntimeError, match="different features"):
        make(features=["other"])


def test_serving_uses_the_versions_the_model_was_trained_with():
    lock = tomllib.loads((ROOT / "models/triage/uv.lock").read_text())
    trained = {p["name"]: p.get("version") for p in lock["package"]}
    text = (ROOT / "serving/requirements.txt").read_text()
    pins = dict(re.findall(r"^([\w-]+)==(\S+)$", text, re.M))
    for name in ("scikit-learn", "numpy", "joblib"):
        assert pins[name] == trained[name], name
