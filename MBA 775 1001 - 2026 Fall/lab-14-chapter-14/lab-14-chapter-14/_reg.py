"""Correlation and simple linear regression helpers for MBA 775, Chapter 14.

One idea runs through the chapter: a regression line fitted to a sample is an
ESTIMATE. Its slope has a standard error, a t-test, and a confidence interval,
exactly like the sample means of Chapters 8-10, and the line predicts with two
kinds of interval (one for the average y at a given x, one for a single y).

The functions here return every piece of the calculation together with the
Excel formula that reproduces it, and `summary_output` lays the results out
the way Excel's Data Analysis > Regression tool does, so the two can be read
side by side.

Math only: the t and F distributions come from _infer.py and _two.py, so
nothing here needs scipy or statsmodels.

You do not need to read this file to do the coursework.
"""

from __future__ import annotations

from math import sqrt

import numpy as np
import pandas as pd

from _infer import t_cdf, t_inv
from _two import f_cdf

__all__ = [
    "simple_regression", "summary_output", "slope_test", "slope_interval",
    "correlation_test", "interval_at", "interval_bands", "residual_table",
    "durbin_watson", "simulate_spurious_regressions", "simulate_correlated",
    "ANSCOMBE", "anscombe_table", "regression_crosswalk", "excel_output_map",
]


# ---------------------------------------------------------------------------
# The fit
# ---------------------------------------------------------------------------

def _xy(x, y):
    x = np.asarray(pd.Series(x, dtype=float), dtype=float)
    y = np.asarray(pd.Series(y, dtype=float), dtype=float)
    keep = ~(np.isnan(x) | np.isnan(y))
    return x[keep], y[keep]


def simple_regression(x, y) -> dict:
    """Least-squares fit of y = b0 + b1 x, with the sums of squares and the
    standard errors computed from deviations (not the 'calculator friendly'
    shortcuts, which magnify rounding).

    Returns a dict of numbers; see `summary_output` for the Excel layout."""
    x, y = _xy(x, y)
    n = len(x)
    if n < 3:
        raise ValueError("need at least 3 ordered pairs")
    xbar, ybar = x.mean(), y.mean()
    sxx = float(((x - xbar) ** 2).sum())
    syy = float(((y - ybar) ** 2).sum())
    sxy = float(((x - xbar) * (y - ybar)).sum())
    if sxx == 0:
        raise ValueError("x has no variation, so no slope can be estimated")
    b1 = sxy / sxx
    b0 = ybar - b1 * xbar
    fitted = b0 + b1 * x
    resid = y - fitted
    sse = float((resid ** 2).sum())
    sst = syy
    ssr = sst - sse
    df_e = n - 2
    mse = sse / df_e
    se = sqrt(mse)
    sb1 = se / sqrt(sxx)
    sb0 = se * sqrt(1.0 / n + xbar ** 2 / sxx)
    r = sxy / sqrt(sxx * syy) if syy > 0 else 0.0
    F = ssr / mse if mse > 0 else np.inf
    t1 = b1 / sb1
    t0 = b0 / sb0
    return {
        "n": n, "x": x, "y": y, "xbar": xbar, "ybar": ybar,
        "sx": sqrt(sxx / (n - 1)), "sy": sqrt(syy / (n - 1)),
        "Sxx": sxx, "Syy": syy, "Sxy": sxy,
        "b0": b0, "b1": b1, "r": r, "R2": ssr / sst if sst > 0 else 0.0,
        "SST": sst, "SSR": ssr, "SSE": sse, "MSR": ssr, "MSE": mse,
        "df_regression": 1, "df_error": df_e, "df_total": n - 1,
        "F": F, "p_F": 1.0 - f_cdf(F, 1, df_e),
        "se": se, "sb0": sb0, "sb1": sb1,
        "t0": t0, "t1": t1,
        "p0": 2 * (1 - t_cdf(abs(t0), df_e)),
        "p1": 2 * (1 - t_cdf(abs(t1), df_e)),
        "adj_R2": 1 - (sse / df_e) / (sst / (n - 1)),
        "fitted": fitted, "residuals": resid,
    }


def summary_output(fit: dict, level: float = 0.95, x_name: str = "x"
                   ) -> dict[str, pd.DataFrame]:
    """The three blocks of Excel's SUMMARY OUTPUT, as DataFrames:
    'Regression Statistics', 'ANOVA', and 'Coefficients'."""
    tc = t_inv(1 - (1 - level) / 2, fit["df_error"])
    lab = f"{level:.0%}"
    stats = pd.DataFrame({"value": [abs(fit["r"]), fit["R2"], fit["adj_R2"],
                                    fit["se"], fit["n"]]},
                         index=["Multiple R", "R Square", "Adjusted R Square",
                                "Standard Error", "Observations"])
    anova = pd.DataFrame(
        {"df": [1, fit["df_error"], fit["df_total"]],
         "SS": [fit["SSR"], fit["SSE"], fit["SST"]],
         "MS": [fit["MSR"], fit["MSE"], np.nan],
         "F": [fit["F"], np.nan, np.nan],
         "Significance F": [fit["p_F"], np.nan, np.nan]},
        index=["Regression", "Residual", "Total"])
    coefs = pd.DataFrame(
        {"Coefficients": [fit["b0"], fit["b1"]],
         "Standard Error": [fit["sb0"], fit["sb1"]],
         "t Stat": [fit["t0"], fit["t1"]],
         "P-value": [fit["p0"], fit["p1"]],
         f"Lower {lab}": [fit["b0"] - tc * fit["sb0"], fit["b1"] - tc * fit["sb1"]],
         f"Upper {lab}": [fit["b0"] + tc * fit["sb0"], fit["b1"] + tc * fit["sb1"]]},
        index=["Intercept", x_name])
    return {"Regression Statistics": stats, "ANOVA": anova, "Coefficients": coefs}


# ---------------------------------------------------------------------------
# Inference
# ---------------------------------------------------------------------------

def slope_test(fit: dict, beta1_0: float = 0.0, alternative: str = "two-sided",
               alpha: float = 0.05) -> pd.Series:
    """t-test of H0: beta1 = beta1_0, with t = (b1 - beta1_0) / s_b1 and
    n - 2 degrees of freedom. Excel's P-value column is the two-sided case
    with beta1_0 = 0."""
    df = fit["df_error"]
    t = (fit["b1"] - beta1_0) / fit["sb1"]
    lower = t_cdf(t, df)
    if alternative == "greater":
        p, crit = 1 - lower, t_inv(1 - alpha, df)
    elif alternative == "less":
        p, crit = lower, -t_inv(1 - alpha, df)
    elif alternative == "two-sided":
        p, crit = 2 * min(lower, 1 - lower), t_inv(1 - alpha / 2, df)
    else:
        raise ValueError("alternative must be two-sided, less, or greater")
    excel = (f"=T.DIST.2T({abs(t):.4f}, {df})" if alternative == "two-sided"
             else f"=T.DIST.RT({t:.4f}, {df})" if alternative == "greater"
             else f"=T.DIST({t:.4f}, {df}, TRUE)")
    return pd.Series({"H0 slope": beta1_0, "alternative": alternative,
                      "b1": fit["b1"], "s_b1": fit["sb1"], "t": t, "df": df,
                      "critical value": crit, "p-value": p, "alpha": alpha,
                      "reject H0?": p <= alpha, "Excel p-value": excel},
                     dtype=object)


def slope_interval(fit: dict, level: float = 0.95) -> pd.Series:
    """b1 +/- t * s_b1 with n - 2 df (Formula 14.21)."""
    tc = t_inv(1 - (1 - level) / 2, fit["df_error"])
    return pd.Series({"b1": fit["b1"], "s_b1": fit["sb1"], "t critical": tc,
                      "margin": tc * fit["sb1"],
                      "lower": fit["b1"] - tc * fit["sb1"],
                      "upper": fit["b1"] + tc * fit["sb1"]})


def correlation_test(fit: dict, alternative: str = "two-sided",
                     alpha: float = 0.05) -> pd.Series:
    """t-test of H0: rho = 0 with t = r / sqrt((1 - r^2)/(n - 2)).
    In simple regression this t is IDENTICAL to the slope's t."""
    r, n = fit["r"], fit["n"]
    t = r / sqrt((1 - r * r) / (n - 2))
    lower = t_cdf(t, n - 2)
    p = {"greater": 1 - lower, "less": lower,
         "two-sided": 2 * min(lower, 1 - lower)}[alternative]
    return pd.Series({"r": r, "n": n, "t": t, "df": n - 2,
                      "alternative": alternative, "p-value": p,
                      "reject H0?": p <= alpha}, dtype=object)


def interval_at(fit: dict, x0: float, level: float = 0.95) -> pd.Series:
    """Point prediction at x0, the confidence interval for the MEAN of y at
    x0 (Formula 14.17) and the prediction interval for ONE new y (14.18)."""
    n, tc = fit["n"], t_inv(1 - (1 - level) / 2, fit["df_error"])
    yhat = fit["b0"] + fit["b1"] * x0
    lever = 1.0 / n + (x0 - fit["xbar"]) ** 2 / fit["Sxx"]
    m_ci = tc * fit["se"] * sqrt(lever)
    m_pi = tc * fit["se"] * sqrt(1 + lever)
    return pd.Series({"x": x0, "predicted y": yhat, "t critical": tc,
                      "CI margin": m_ci, "CI lower": yhat - m_ci,
                      "CI upper": yhat + m_ci, "PI margin": m_pi,
                      "PI lower": yhat - m_pi, "PI upper": yhat + m_pi,
                      "inside the data's x range?":
                          bool(fit["x"].min() <= x0 <= fit["x"].max())},
                     dtype=object)


def interval_bands(fit: dict, grid, level: float = 0.95) -> pd.DataFrame:
    """CI and PI limits across a grid of x values, for drawing."""
    rows = [interval_at(fit, float(g), level) for g in grid]
    out = pd.DataFrame(rows).set_index("x")
    return out[["predicted y", "CI lower", "CI upper", "PI lower", "PI upper"]].astype(float)


def residual_table(fit: dict) -> pd.DataFrame:
    return pd.DataFrame({"x": fit["x"], "y": fit["y"], "predicted y": fit["fitted"],
                         "residual": fit["residuals"]})


def durbin_watson(residuals) -> float:
    """d = sum (e_t - e_{t-1})^2 / sum e_t^2. Near 2: no autocorrelation;
    near 0: strong positive autocorrelation (Chapter 16)."""
    e = np.asarray(residuals, dtype=float)
    return float((np.diff(e) ** 2).sum() / (e ** 2).sum())


# ---------------------------------------------------------------------------
# Simulations and reference data
# ---------------------------------------------------------------------------

def simulate_spurious_regressions(n: int = 200, reps: int = 2_000,
                                  alpha: float = 0.05, seed: int = 20261114
                                  ) -> pd.Series:
    """Regress one random walk on another, INDEPENDENT, random walk `reps`
    times. The true slope is zero, so a valid test would reject 5% of the
    time. For comparison, do the same with independent white noise."""
    rng = np.random.default_rng(seed)
    rej_walk = rej_noise = 0
    dws = []
    for _ in range(reps):
        a, b = rng.normal(size=(2, n))
        fw = simple_regression(np.cumsum(a), np.cumsum(b))
        fn = simple_regression(a, b)
        rej_walk += fw["p1"] <= alpha
        rej_noise += fn["p1"] <= alpha
        dws.append(durbin_watson(fw["residuals"]))
    return pd.Series({"observations per series": n, "simulated pairs": reps,
                      "random walks: share 'significant'": rej_walk / reps,
                      "white noise: share 'significant'": rej_noise / reps,
                      "random walks: median Durbin-Watson": float(np.median(dws)),
                      "nominal alpha": alpha})


def simulate_correlated(rho: float, n: int = 300, seed: int = 20261114):
    """n pairs from a bivariate normal with correlation rho."""
    rng = np.random.default_rng(seed)
    z1, z2 = rng.normal(size=(2, n))
    return z1, rho * z1 + sqrt(1 - rho * rho) * z2


# Anscombe (1973), "Graphs in Statistical Analysis", The American
# Statistician 27(1): 17-21. Public domain.
ANSCOMBE = {
    "I":   ([10, 8, 13, 9, 11, 14, 6, 4, 12, 7, 5],
            [8.04, 6.95, 7.58, 8.81, 8.33, 9.96, 7.24, 4.26, 10.84, 4.82, 5.68]),
    "II":  ([10, 8, 13, 9, 11, 14, 6, 4, 12, 7, 5],
            [9.14, 8.14, 8.74, 8.77, 9.26, 8.10, 6.13, 3.10, 9.13, 7.26, 4.74]),
    "III": ([10, 8, 13, 9, 11, 14, 6, 4, 12, 7, 5],
            [7.46, 6.77, 12.74, 7.11, 7.81, 8.84, 6.08, 5.39, 8.15, 6.42, 5.73]),
    "IV":  ([8, 8, 8, 8, 8, 8, 8, 19, 8, 8, 8],
            [6.58, 5.76, 7.71, 8.84, 8.47, 7.04, 5.25, 12.50, 5.56, 7.91, 6.89]),
}


def anscombe_table() -> pd.DataFrame:
    rows = {}
    for k, (x, y) in ANSCOMBE.items():
        f = simple_regression(x, y)
        rows[k] = {"mean x": f["xbar"], "mean y": f["ybar"], "r": f["r"],
                   "b0": f["b0"], "b1": f["b1"], "R2": f["R2"],
                   "slope p-value": f["p1"]}
    return pd.DataFrame(rows).T


def excel_output_map() -> pd.DataFrame:
    rows = [
        ("Multiple R", "|r|", "the sign is dropped: check the slope's sign"),
        ("R Square", "R^2 = SSR/SST = r^2", "share of the variation in y the line accounts for"),
        ("Adjusted R Square", "Chapter 15", "ignore until multiple regression"),
        ("Standard Error (top block)", "s_e = sqrt(SSE/(n-2))", "typical size of a residual, in y's units"),
        ("Observations", "n", ""),
        ("ANOVA: SS", "SSR, SSE, SST", "Excel says Residual for error"),
        ("ANOVA: F", "MSR / MSE", "equals (t Stat for the slope)^2"),
        ("Significance F", "p-value of the F test", "equals the slope's P-value"),
        ("Coefficients", "b0 (Intercept), b1 (x row)", ""),
        ("Standard Error (x row)", "s_b1", "NOT s_e: same label, different number"),
        ("t Stat (x row)", "b1 / s_b1", "test of H0: beta1 = 0"),
        ("P-value (x row)", "two-tailed p", "halve it for a one-tailed test if b1 has the predicted sign"),
        ("Lower 95% / Upper 95%", "b1 -/+ t * s_b1", "confidence interval for the slope"),
    ]
    return pd.DataFrame(rows, columns=["Excel label", "what it is", "note"]).set_index("Excel label")


def regression_crosswalk() -> pd.DataFrame:
    rows = [
        ("correlation r", "=CORREL(ys, xs)", "same either order"),
        ("slope b1", "=SLOPE(ys, xs)", "y range first"),
        ("intercept b0", "=INTERCEPT(ys, xs)", ""),
        ("R^2", "=RSQ(ys, xs)", ""),
        ("standard error of the estimate s_e", "=STEYX(ys, xs)", ""),
        ("prediction y-hat at x", "=FORECAST.LINEAR(x, ys, xs)", "point estimate only"),
        ("everything at once", "Data > Data Analysis > Regression", "tick Residuals and Residual Plots"),
        ("two-tailed p from t", "=T.DIST.2T(ABS(t), n-2)", ""),
        ("t critical for a 95% interval", "=T.INV.2T(0.05, n-2)", ""),
        ("p-value of F", "=F.DIST.RT(F, 1, n-2)", "same as the slope's two-tailed p"),
    ]
    return pd.DataFrame(rows, columns=["task", "Excel", "note"]).set_index("task")
