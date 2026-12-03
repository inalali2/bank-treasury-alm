"""Yield curve and the BCBS IRRBB interest rate shock scenarios."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from . import config

Shock = Callable[[np.ndarray], np.ndarray]


def _zero(t):
    return np.zeros_like(np.asarray(t, dtype=float))


@dataclass
class Curve:
    """Zero rate curve (decimals), linear interpolation, flat beyond the ends.

    Par yields from the Bank of Canada are used as zero rates. That is a standard
    simplification for a risk model at this level and is noted in the README.
    """
    tenors: np.ndarray
    rates: np.ndarray
    shock: Shock = field(default=_zero)
    floor: bool = True
    name: str = "Base"

    def __post_init__(self):
        order = np.argsort(self.tenors)
        self.tenors = np.asarray(self.tenors, dtype=float)[order]
        self.rates = np.asarray(self.rates, dtype=float)[order]

    def base_rate(self, t):
        return np.interp(np.asarray(t, dtype=float), self.tenors, self.rates)

    def rate(self, t):
        t = np.asarray(t, dtype=float)
        base = self.base_rate(t)
        shocked = base + self.shock(t)
        if not self.floor:
            return shocked
        # BCBS post-shock lower bound: -100bp at t=0, rising 5bp a year to 0 at 20 years.
        # If today's rate is already below the bound, today's rate is the bound.
        bound = np.minimum(-0.01 + 0.0005 * t, 0.0)
        return np.maximum(shocked, np.minimum(base, bound))

    def df(self, t):
        t = np.asarray(t, dtype=float)
        return (1.0 + self.rate(t)) ** (-t)

    def with_shock(self, shock: Shock, name: str) -> "Curve":
        return Curve(self.tenors, self.rates, shock, self.floor, name)

    def bumped(self, bp: float, name: str = "Bumped") -> "Curve":
        b = bp / 1e4
        return self.with_shock(lambda t: np.full_like(np.asarray(t, dtype=float), b), name)


def scenario_shocks(sizes: dict | None = None) -> dict[str, Shock]:
    """The six standardised IRRBB scenarios (BCBS 2016), sizes in basis points."""
    s = sizes or config.SHOCK_BP
    P, S, L = s["parallel"] / 1e4, s["short"] / 1e4, s["long"] / 1e4

    def short(t):
        return S * np.exp(-np.asarray(t, dtype=float) / 4)

    def long(t):
        return L * (1 - np.exp(-np.asarray(t, dtype=float) / 4))

    return {
        "Parallel up": lambda t: np.full_like(np.asarray(t, dtype=float), P),
        "Parallel down": lambda t: np.full_like(np.asarray(t, dtype=float), -P),
        "Steepener": lambda t: -0.65 * np.abs(short(t)) + 0.9 * np.abs(long(t)),
        "Flattener": lambda t: 0.8 * np.abs(short(t)) - 0.6 * np.abs(long(t)),
        "Short up": short,
        "Short down": lambda t: -short(t),
    }


def scenario_curves(base: Curve, sizes: dict | None = None) -> dict[str, Curve]:
    return {k: base.with_shock(v, k) for k, v in scenario_shocks(sizes).items()}


def key_rate_curves(base: Curve, tenors=None, bp: float = 1.0) -> dict[float, Curve]:
    """Triangular 1bp bumps centred on each key tenor; together they add up to a parallel bump."""
    k = list(tenors or config.KEY_RATE_TENORS)
    out = {}
    for i, tk in enumerate(k):
        lo = k[i - 1] if i > 0 else None
        hi = k[i + 1] if i < len(k) - 1 else None

        def bump(t, tk=tk, lo=lo, hi=hi):
            t = np.asarray(t, dtype=float)
            w = np.zeros_like(t)
            if lo is None:
                w = np.where(t <= tk, 1.0, w)
            else:
                w = np.where((t > lo) & (t <= tk), (t - lo) / (tk - lo), w)
            if hi is None:
                w = np.where(t > tk, 1.0, w)
            else:
                w = np.where((t > tk) & (t < hi), (hi - t) / (hi - tk), w)
            return w * bp / 1e4

        out[tk] = base.with_shock(bump, f"KR {tk}")
    return out
