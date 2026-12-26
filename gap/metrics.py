"""Scoring rules and week-by-week resampling. Lower is better for all three scores."""

import numpy as np

OUTCOMES = "HDA"


def outcome_index(results):
    return np.array([OUTCOMES.index(r) for r in results])


def log_loss(p, y):
    return -np.log(p[np.arange(len(y)), y])


def brier(p, y):
    return ((p - np.eye(3)[y]) ** 2).sum(axis=1)


def rps(p, y):
    """Ranked probability score: a draw counts as closer to a home win than an away win does."""
    return ((p.cumsum(axis=1) - np.eye(3)[y].cumsum(axis=1))[:, :2] ** 2).sum(axis=1) / 2


def accuracy(p, y):
    return (p.argmax(axis=1) == y).astype(float)


def week_draws(weeks, columns, n_boot=10_000, seed=0):
    """Resample whole weeks. Returns n_boot means for each column of per-match values."""
    _, block = np.unique(weeks, return_inverse=True)
    n_blocks = block.max() + 1
    values = np.column_stack([*columns, np.ones(len(block))])
    sums = np.zeros((n_blocks, values.shape[1]))
    np.add.at(sums, block, values)
    rng = np.random.default_rng(seed)
    counts = rng.multinomial(n_blocks, np.full(n_blocks, 1 / n_blocks), size=n_boot)
    totals = counts @ sums
    return totals[:, :-1] / totals[:, -1:]


def interval(draws):
    low, high = np.nanpercentile(draws, [2.5, 97.5])
    return float(low), float(high)


def mean_ci(weeks, values):
    return float(np.mean(values)), *interval(week_draws(weeks, [values])[:, 0])


def share_recovered(weeks, base, model, market):
    """Share of the market's improvement over average rates that the model also achieves."""
    draws = week_draws(weeks, [base, model, market])
    share = (base.mean() - model.mean()) / (base.mean() - market.mean())
    return float(share), *interval((draws[:, 0] - draws[:, 1]) / (draws[:, 0] - draws[:, 2]))
