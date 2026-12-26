"""The forecasting models. Each one sees only matches played before the day it forecasts."""

import numpy as np

MAX_GOALS = 12


def elo_ratings(matches, k=20.0, home_edge=65.0, newcomer=1350.0):
    """Pre-match rating gap (home minus away, home edge included) for matches in date order.

    Uses only win, draw or loss. Clubs entering from below the Championship start at `newcomer`.
    """
    start = {"E0": 1500.0, "E1": newcomer}
    ratings, gaps = {}, []
    actual = {"H": 1.0, "D": 0.5, "A": 0.0}
    for division, home, away, result in matches[["division", "home", "away", "result"]].to_numpy():
        gap = (ratings.setdefault(home, start[division]) + home_edge
               - ratings.setdefault(away, start[division]))  # fmt: skip
        gaps.append(gap)
        if result in actual:  # upcoming fixtures have no result yet
            change = k * (actual[result] - 1 / (1 + 10 ** (-gap / 400)))
            ratings[home] += change
            ratings[away] -= change
    return np.array(gaps)


def outcome_probabilities(home_rate, away_rate, rho=0.0):
    """Home, draw and away chances from two Poisson goal rates.

    rho is the Dixon-Coles adjustment, which shifts weight between 0-0, 1-1, 1-0 and 0-1.
    """
    goals = np.arange(MAX_GOALS + 1)
    log_factorial = np.concatenate([[0], np.log(goals[1:]).cumsum()])

    def pmf(rate):
        rate = np.asarray(rate, dtype=float)[:, None]
        return np.exp(goals * np.log(rate) - rate - log_factorial)

    grid = pmf(home_rate)[:, :, None] * pmf(away_rate)[:, None, :]
    grid[:, 0, 0] *= 1 - home_rate * away_rate * rho
    grid[:, 0, 1] *= 1 + home_rate * rho
    grid[:, 1, 0] *= 1 + away_rate * rho
    grid[:, 1, 1] *= 1 - rho
    lower = np.tril(np.ones(grid.shape[1:]), -1)
    p = np.column_stack([
        (grid * lower).sum(axis=(1, 2)),
        np.trace(grid, axis1=1, axis2=2),
        (grid * lower.T).sum(axis=(1, 2)),
    ])  # fmt: skip
    return p / p.sum(axis=1, keepdims=True)


class GoalsModel:
    """Poisson goals model: each club has an attack and a defence rating.

    Recent matches count more (weight halves every `half_life` days). `ridge` pulls clubs with
    little evidence toward average, the same thing a normal prior does in a Bayesian model.
    `shots_weight` mixes in goals implied by shots on target, a steadier sign of strength.
    """

    def __init__(self, half_life=365.0, ridge=3.0, shots_weight=0.0, rho=0.0, years=5):
        self.half_life, self.ridge, self.shots_weight = half_life, ridge, shots_weight
        self.rho, self.years = rho, years
        self.beta = None

    def prepare(self, matches):
        """Index a date-ordered table once so that daily refits are fast."""
        teams = np.unique(matches[["home", "away"]].to_numpy().ravel())
        self.index = index = {t: i for i, t in enumerate(teams)}
        self.n_teams = len(teams)
        self.home = matches["home"].map(index).to_numpy()
        self.away = matches["away"].map(index).to_numpy()
        self.top = (matches["division"] == "E0").to_numpy().astype(float)
        self.day = matches["match_date"].to_numpy().astype("datetime64[D]").astype(int)
        columns = ["home_goals", "away_goals", "home_sot", "away_sot"]
        self.stats = matches[columns].astype(float).to_numpy()
        self.beta = np.zeros(2 * self.n_teams + 3)
        return self

    def _design(self, rows):
        """Each goal count depends on five ratings: which ones, and with what sign.

        Attacks come first, then defences, then intercept, home edge and Premier League effect.
        """
        n, t = len(rows), self.n_teams
        home, away = self.home[rows], self.away[rows]
        which = np.empty((2 * n, 5), dtype=int)
        which[:, 0] = np.concatenate([home, away])
        which[:, 1] = t + np.concatenate([away, home])
        which[:, 2:] = [2 * t, 2 * t + 1, 2 * t + 2]
        sign = np.empty((2 * n, 5))
        sign[:] = [1, -1, 1, 0, 0]
        sign[:n, 3] = 1
        sign[:, 4] = np.tile(self.top[rows], 2)
        return which, sign

    def fit(self, day):
        """Fit on matches strictly before `day`."""
        stop = np.searchsorted(self.day, day)
        rows = np.arange(np.searchsorted(self.day, day - 365 * self.years), stop)
        rows = rows[~np.isnan(self.stats[rows, 0])]
        if not len(rows):  # nothing has been played yet
            return self
        weight = np.tile(0.5 ** ((day - self.day[rows]) / self.half_life), 2)
        goals = self.stats[rows, :2].T.ravel()
        shots = self.stats[rows, 2:].T.ravel()
        known = ~np.isnan(shots)
        per_shot = (weight * goals)[known].sum() / (weight * shots)[known].sum()
        implied = np.where(known, per_shot * np.nan_to_num(shots), goals)
        target = (1 - self.shots_weight) * goals + self.shots_weight * implied

        which, sign = self._design(rows)
        size = len(self.beta)
        pairs = (which[:, :, None] * size + which[:, None, :]).ravel()
        products = sign[:, :, None] * sign[:, None, :]
        penalty = np.where(np.arange(size) < 2 * self.n_teams, self.ridge, 1e-6)
        beta = self.beta
        for _ in range(25):  # Newton's method
            rate = np.exp(np.clip((beta[which] * sign).sum(axis=1), -4, 3))
            pull = (weight * (target - rate))[:, None] * sign
            gradient = np.bincount(which.ravel(), pull.ravel(), size) - penalty * beta
            curvature = (products * (weight * rate)[:, None, None]).ravel()
            hessian = np.bincount(pairs, curvature, size * size).reshape(size, size)
            step = np.linalg.solve(hessian + np.diag(penalty), gradient)
            beta = beta + step
            if np.abs(step).max() < 1e-6:
                break
        self.beta = beta
        return self

    def rates(self, rows):
        which, sign = self._design(rows)
        rate = np.exp((self.beta[which] * sign).sum(axis=1))
        return rate[: len(rows)], rate[len(rows) :]

    def rates_for(self, home, away):
        """Expected goals for Premier League fixtures that are not in the table."""
        t, common = self.n_teams, self.beta[2 * self.n_teams] + self.beta[2 * self.n_teams + 2]
        h, a = home.map(self.index).to_numpy(), away.map(self.index).to_numpy()
        return (np.exp(self.beta[h] - self.beta[t + a] + common + self.beta[2 * t + 1]),
                np.exp(self.beta[a] - self.beta[t + h] + common))  # fmt: skip

    def walk_forward(self, matches, wanted, refit_days=1):
        """Expected goals for the `wanted` rows, refitting before each day (or every few days)."""
        self.prepare(matches)
        wanted = np.asarray(wanted)
        home, away = np.zeros(len(wanted)), np.zeros(len(wanted))
        block = self.day[wanted] // refit_days
        for b in np.unique(block):
            here = np.flatnonzero(block == b)
            self.fit(self.day[wanted[here]].min())
            home[here], away[here] = self.rates(wanted[here])
        return home, away
