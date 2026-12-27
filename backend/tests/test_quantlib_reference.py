"""Frozen synthetic references generated with QuantLib-Python 1.40, never imported here.

Evaluation date 2025-01-02. Actual365Fixed, NullCalendar, continuous FlatForward r and q,
BlackConstantVol, BlackScholesMertonProcess, PlainVanillaPayoff, EuropeanExercise(today + days),
AnalyticEuropeanEngine. Columns contain NPV() and delta(). impliedVolatility(NPV, process,
1e-12, 500, 1e-5, 5) matched the listed input sigma to 12 decimal places.
"""

from datetime import date, timedelta

import pytest

from app.analytics.delta import calculate_delta
from app.analytics.implied_vol import solve_implied_vol
from app.analytics.pricing import bsm_price, year_fraction


@pytest.mark.parametrize(
    "kind,s,k,days,r,q,iv,price,delta",
    [
        ("put", 100, 100, 365, 0.05, 0.0, 0.2, 5.573526022256966, -0.36316934882438073),
        ("call", 100, 100, 365, 0.05, 0.0, 0.2, 10.450583572185575, 0.6368306511756195),
        ("put", 150, 137, 30, 0.04, 0.015, 0.35, 1.3781598897293883, -0.16479919548993294),
        ("call", 150, 137, 30, 0.04, 0.015, 0.35, 14.643013702980081, 0.833968687478003),
        ("put", 90, 94, 7, -0.01, 0.03, 0.72, 6.046342463742961, -0.6528184687189497),
        ("call", 90, 94, 7, -0.01, 0.03, 0.72, 1.9765474087963808, 0.34660635429303627),
        ("put", 420, 455, 92, 0.028, -0.012, 0.24, 39.66827495527059, -0.7007158007514828),
        ("call", 420, 455, 92, 0.028, -0.012, 0.24, 9.140427447341326, 0.30231343567472646),
        ("put", 40, 30, 11, 0.07, 0.125, 1.25, 0.3269826877351397, -0.07656083133901916),
        ("call", 40, 30, 11, 0.07, 0.125, 1.25, 10.239802187182038, 0.9196791320806155),
    ],
)
def test_quantlib_140_european(kind, s, k, days, r, q, iv, price, delta):
    today = date(2025, 1, 2)
    t = year_fraction(today, today + timedelta(days=days))
    assert bsm_price(s, k, t, r, q, iv, kind) == pytest.approx(price, abs=1e-11)
    assert calculate_delta(s, k, t, r, q, iv, kind) == pytest.approx(delta, abs=1e-12)
    # Invert the independent price, never the price just computed.
    assert solve_implied_vol(price, s, k, t, r, q, kind) == pytest.approx(iv, abs=1.2e-6)
