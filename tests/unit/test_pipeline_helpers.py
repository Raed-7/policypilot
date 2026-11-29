import pytest

from policypilot.pipeline import confidence_label


@pytest.mark.parametrize(("support", "label"), [(0.80, "high"), (0.64, "high"), (0.60, "medium"), (0.54, "medium"), (0.40, "low")])
def test_confidence_label_is_relative_to_threshold(support, label):
    assert confidence_label(support, 0.54) == label
