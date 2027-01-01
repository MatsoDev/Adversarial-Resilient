"""Shape/contract tests for the demo CNN model."""

from __future__ import annotations

import pytest
import torch
from src.models.baseline_mlp import SmallCNN


def test_small_cnn_output_shape_and_custom_class_count():
    model = SmallCNN(num_classes=10).eval()
    with torch.no_grad():
        assert tuple(model(torch.zeros(2, 1, 28, 28)).shape) == (2, 10)

    three_classes = SmallCNN(num_classes=3).eval()
    with torch.no_grad():
        assert tuple(three_classes(torch.zeros(2, 1, 28, 28)).shape) == (2, 3)


def test_small_cnn_rejects_wrong_channel_count():
    model = SmallCNN().eval()
    with pytest.raises(RuntimeError):
        model(torch.zeros(2, 3, 28, 28))
