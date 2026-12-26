"""Turn bookmaker odds into probabilities by removing the built-in margin, three ways."""

import numpy as np


def _solve(total_at, low, high):
    """Bisection, one unknown per match. total_at must decrease as its argument grows."""
    low, high = low.astype(float), np.full(len(low), float(high))
    for _ in range(60):
        mid = (low + high) / 2
        too_big = total_at(mid) > 1
        low, high = np.where(too_big, mid, low), np.where(too_big, high, mid)
    return (low + high) / 2


def proportional(odds):
    """Scale all three down by the same factor."""
    q = 1 / odds
    return q / q.sum(axis=1, keepdims=True)


def power(odds):
    """Raise each to a common power, which takes more margin from outsiders."""
    q = 1 / odds
    k = _solve(lambda k: (q ** k[:, None]).sum(axis=1), np.full(len(q), 0.5), 3.0)
    p = q ** k[:, None]
    return p / p.sum(axis=1, keepdims=True)


def shin(odds):
    """Shin (1993): the margin protects the bookmaker against a share z of informed bettors."""
    q = 1 / odds
    book = q.sum(axis=1, keepdims=True)

    def probabilities(z):
        z = z[:, None]
        return (np.sqrt(z**2 + 4 * (1 - z) * q**2 / book) - z) / (2 * (1 - z))

    z = _solve(lambda z: probabilities(z).sum(axis=1), np.zeros(len(q)), 0.4)
    p = probabilities(z)
    return p / p.sum(axis=1, keepdims=True)


METHODS = {"proportional": proportional, "power": power, "shin": shin}
