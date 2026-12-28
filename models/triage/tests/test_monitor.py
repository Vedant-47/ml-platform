import pytest

from monitor import decide


@pytest.mark.parametrize("recall,attacks,hour,expected", [
    (None, 0, 6, "wait"),
    (0.2, 50, 11, "wait"),      # too few labels to judge
    (0.90, 500, 11, "wait"),    # healthy
    (0.30, 500, 8, "wait"),     # degraded, labels not ready
    (0.30, 500, 11, "retrain"),
])
def test_decide(recall, attacks, hour, expected):
    assert decide(recall, attacks, 0.92, hour)[0] == expected
