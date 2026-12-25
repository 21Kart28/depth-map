import pytest
from run_ask import f1


@pytest.mark.parametrize(
    "named, labeled, score",
    [
        ({"a", "b"}, {"a", "b"}, 1.0),
        (set(), set(), 1.0),
        ({"a"}, set(), 0.0),
        (set(), {"a"}, 0.0),
        # half of the named and one of the three labeled
        ({"a", "x"}, {"a", "b", "c"}, 0.4),
    ],
)
def test_f1(named, labeled, score):
    assert f1(named, labeled) == pytest.approx(score)
