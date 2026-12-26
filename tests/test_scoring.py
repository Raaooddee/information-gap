import numpy as np
import pytest

from gap import market, metrics
from gap.models import outcome_probabilities


def test_scores_by_hand():
    p, y = np.array([[0.5, 0.3, 0.2]]), np.array([0])
    assert metrics.log_loss(p, y)[0] == pytest.approx(-np.log(0.5))
    assert metrics.brier(p, y)[0] == pytest.approx(0.25 + 0.09 + 0.04)
    assert metrics.rps(p, y)[0] == pytest.approx((0.25 + 0.04) / 2)


@pytest.mark.parametrize("name", market.METHODS)
def test_margin_removal(name):
    fair = np.array([[0.5, 0.3, 0.2], [0.85, 0.1, 0.05]])
    assert market.METHODS[name](1 / fair) == pytest.approx(fair, abs=1e-6)
    p = market.METHODS[name](1 / (fair * 1.06))
    assert p.sum(axis=1) == pytest.approx([1, 1])
    assert (np.diff(p, axis=1) < 0).all()


def test_goal_rates_to_outcomes():
    p = outcome_probabilities(np.array([1.6]), np.array([1.1]))
    rng = np.random.default_rng(1)
    diff = np.sign(rng.poisson(1.6, 400_000) - rng.poisson(1.1, 400_000))
    assert p[0] == pytest.approx([(diff == s).mean() for s in (1, 0, -1)], abs=0.004)
    more_draws = outcome_probabilities(np.array([1.6]), np.array([1.1]), rho=-0.1)
    assert more_draws[0, 1] > p[0, 1]


def test_intervals_respect_weeks():
    """Identical results within a week carry less information, so the interval must widen."""
    rng = np.random.default_rng(0)
    values = np.repeat(rng.normal(size=60), 10)
    by_week = metrics.mean_ci(np.repeat(np.arange(60), 10), values)
    by_match = metrics.mean_ci(np.arange(600), values)
    assert by_week[2] - by_week[1] > 2 * (by_match[2] - by_match[1])
