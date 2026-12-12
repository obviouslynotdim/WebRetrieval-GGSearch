import importlib.util
import math
from pathlib import Path

import pytest

path = Path(__file__).resolve().parents[1] / "eval" / "evaluate.py"
spec = importlib.util.spec_from_file_location("evaluate", path)
evaluate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluate)


def test_precision_at_10():
    assert evaluate.precision_at([2, 0, 1, 0, 0, 0, 0, 0, 0, 0]) == 0.2
    assert evaluate.precision_at([1] * 3) == 0.3          # fewer than 10 results still divides by 10
    assert evaluate.precision_at([]) == 0


def test_reciprocal_rank():
    assert evaluate.reciprocal_rank([0, 0, 1]) == pytest.approx(1 / 3)
    assert evaluate.reciprocal_rank([2]) == 1
    assert evaluate.reciprocal_rank([0] * 10 + [2]) == 0   # beyond rank 10 doesn't count


def test_ndcg():
    # perfect order scores 1
    assert evaluate.ndcg_at([2, 1, 0], [2, 1, 0]) == pytest.approx(1)
    # swapped: (2^1-1)/log2(2) + (2^2-1)/log2(3) over the ideal 3/1 + 1/log2(3)
    expected = (1 + 3 / math.log2(3)) / (3 + 1 / math.log2(3))
    assert evaluate.ndcg_at([1, 2], [2, 1]) == pytest.approx(expected)
    # a relevant doc judged but not retrieved still counts in the ideal
    assert evaluate.ndcg_at([0, 0], [2]) == 0
    assert evaluate.ndcg_at([], []) == 0
