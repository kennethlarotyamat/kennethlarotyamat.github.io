"""Multiple regression helpers for MBA 775, Chapter 15.

One idea runs through the chapter: each coefficient in a multiple regression
answers "how does y differ with this x, HOLDING THE OTHER x's FIXED?" Which
other x's are in the model changes the answer. Inference is Chapter 14's
t-test, one coefficient at a time, plus F tests for groups of coefficients.

The functions here return every piece of the calculation, and
`summary_output` lays the results out the way Excel's Data Analysis >
Regression tool does, so the two can be read side by side.

Math only: least squares by linear algebra (numpy), and the t and F
distributions from _infer.py and _two.py. Nothing here needs scipy or
statsmodels.

You do not need to read this file to do the coursework.
"""

from __future__ import annotations

from itertools import combinations
from math import sqrt

import numpy as np
import pandas as pd

from _infer import t_cdf, t_inv
from _two import f_cdf, f_inv

__all__ = [
    "multiple_regression", "summary_output", "coefficient_table",
    "partial_f_test", "predict_at", "dummies", "vif_table", "correlation_with",
    "stepwise", "best_subsets", "loocv_rmse", "simulate_noise_selection",
    "camry", "hot_dogs", "shoes", "activations", "airfare",
    "excel_output_map", "regression_crosswalk",
]


# ---------------------------------------------------------------------------
# The fit
# ---------------------------------------------------------------------------

def _design(X, y):
    X = pd.DataFrame(X).astype(float)
    y = pd.Series(np.asarray(y, dtype=float), index=X.index)
    keep = X.notna().all(axis=1) & y.notna()
    return X[keep], y[keep]


def multiple_regression(X, y, y_name: str = "y") -> dict:
    """Least-squares fit of y = b0 + b1 x1 + ... + bk xk.

    X is a DataFrame (one column per independent variable, named); y is a
    list or Series. Returns a dict of numbers; see `summary_output` for the
    Excel layout."""
    X, y = _design(X, y)
    names = list(X.columns)
    n, k = X.shape
    if n <= k + 1:
        raise ValueError(f"need more than k + 1 = {k + 1} observations; have {n}")
    A = np.column_stack([np.ones(n), X.to_numpy()])
    if np.linalg.matrix_rank(A) < k + 1:
        raise ValueError("the x's are perfectly collinear (the dummy-variable "
                         "trap?): one column is an exact combination of others")
    AtA_inv = np.linalg.inv(A.T @ A)
    b = AtA_inv @ A.T @ y.to_numpy()
    fitted = A @ b
    resid = y.to_numpy() - fitted
    sse = float(resid @ resid)
    sst = float(((y - y.mean()) ** 2).sum())
    ssr = sst - sse
    df_r, df_e = k, n - k - 1
    mse = sse / df_e
    se = sqrt(mse)
    sb = np.sqrt(np.diag(AtA_inv) * mse)
    t = b / sb
    p = np.array([2 * (1 - t_cdf(abs(v), df_e)) for v in t])
    F = (ssr / df_r) / mse if mse > 0 else np.inf
    return {
        "n": n, "k": k, "names": names, "y_name": y_name, "X": X, "y": y,
        "b": pd.Series(b, index=["Intercept"] + names),
        "sb": pd.Series(sb, index=["Intercept"] + names),
        "t": pd.Series(t, index=["Intercept"] + names),
        "p": pd.Series(p, index=["Intercept"] + names),
        "SST": sst, "SSR": ssr, "SSE": sse, "MSR": ssr / df_r, "MSE": mse,
        "df_regression": df_r, "df_error": df_e, "df_total": n - 1,
        "R2": ssr / sst, "adj_R2": 1 - (sse / df_e) / (sst / (n - 1)),
        "multiple_R": sqrt(max(ssr / sst, 0.0)), "se": se,
        "F": F, "p_F": 1.0 - f_cdf(F, df_r, df_e),
        "fitted": pd.Series(fitted, index=X.index),
        "residuals": pd.Series(resid, index=X.index),
        "AtA_inv": AtA_inv,
    }


def summary_output(fit: dict, level: float = 0.95) -> dict[str, pd.DataFrame]:
    """The three blocks of Excel's SUMMARY OUTPUT, as DataFrames:
    'Regression Statistics', 'ANOVA', and 'Coefficients'."""
    stats = pd.DataFrame({"value": [fit["multiple_R"], fit["R2"], fit["adj_R2"],
                                    fit["se"], fit["n"]]},
                         index=["Multiple R", "R Square", "Adjusted R Square",
                                "Standard Error", "Observations"])
    anova = pd.DataFrame(
        {"df": [fit["df_regression"], fit["df_error"], fit["df_total"]],
         "SS": [fit["SSR"], fit["SSE"], fit["SST"]],
         "MS": [fit["MSR"], fit["MSE"], np.nan],
         "F": [fit["F"], np.nan, np.nan],
         "Significance F": [fit["p_F"], np.nan, np.nan]},
        index=["Regression", "Residual", "Total"])
    return {"Regression Statistics": stats, "ANOVA": anova,
            "Coefficients": coefficient_table(fit, level)}


def coefficient_table(fit: dict, level: float = 0.95) -> pd.DataFrame:
    """Coefficients, standard errors, t Stat, two-tailed P-value and the
    confidence interval, with n - k - 1 degrees of freedom."""
    tc = t_inv(1 - (1 - level) / 2, fit["df_error"])
    lab = f"{level:.0%}"
    return pd.DataFrame({"Coefficients": fit["b"], "Standard Error": fit["sb"],
                         "t Stat": fit["t"], "P-value": fit["p"],
                         f"Lower {lab}": fit["b"] - tc * fit["sb"],
                         f"Upper {lab}": fit["b"] + tc * fit["sb"]})


# ---------------------------------------------------------------------------
# Inference for groups of coefficients, and prediction
# ---------------------------------------------------------------------------

def partial_f_test(full: dict, restricted: dict, alpha: float = 0.05) -> pd.Series:
    """F test that the q coefficients in `full` but not in `restricted` are
    all zero:

        F = [(SSE_restricted - SSE_full) / q] / [SSE_full / (n - k - 1)].

    In Excel: run both regressions and read SSE from each ANOVA table's
    Residual row. The restricted model must use a subset of the full
    model's x's and the same observations."""
    dropped = [v for v in full["names"] if v not in restricted["names"]]
    extra = [v for v in restricted["names"] if v not in full["names"]]
    if extra or not dropped:
        raise ValueError("the restricted model must use a strict subset of the full model's x's")
    if full["n"] != restricted["n"]:
        raise ValueError("the two models must use the same observations")
    q, df_e = len(dropped), full["df_error"]
    F = ((restricted["SSE"] - full["SSE"]) / q) / (full["SSE"] / df_e)
    p = 1 - f_cdf(F, q, df_e)
    return pd.Series({"variables tested": ", ".join(dropped),
                      "SSE restricted": restricted["SSE"], "SSE full": full["SSE"],
                      "q (numerator df)": q, "denominator df": df_e, "F": F,
                      "critical value": f_inv(1 - alpha, q, df_e),
                      "p-value": p, "alpha": alpha, "reject H0?": p <= alpha,
                      "Excel p-value": f"=F.DIST.RT({F:.4f}, {q}, {df_e})"},
                     dtype=object)


def predict_at(fit: dict, x0: dict, level: float = 0.95) -> pd.Series:
    """Point prediction at the x values in `x0` (a dict by name), with the
    confidence interval for the MEAN of y and the prediction interval for
    ONE new y. Both use n - k - 1 df. (The textbook needs the PHStat add-in
    for these; Excel's own tool does not produce them.)"""
    missing = [v for v in fit["names"] if v not in x0]
    if missing:
        raise ValueError(f"x0 needs a value for {missing}")
    a = np.array([1.0] + [float(x0[v]) for v in fit["names"]])
    yhat = float(a @ fit["b"].to_numpy())
    h = float(a @ fit["AtA_inv"] @ a)
    tc = t_inv(1 - (1 - level) / 2, fit["df_error"])
    m_ci = tc * fit["se"] * sqrt(h)
    m_pi = tc * fit["se"] * sqrt(1 + h)
    inside = all(fit["X"][v].min() <= x0[v] <= fit["X"][v].max() for v in fit["names"])
    return pd.Series({"predicted y": yhat, "t critical": tc,
                      "CI margin": m_ci, "CI lower": yhat - m_ci, "CI upper": yhat + m_ci,
                      "PI margin": m_pi, "PI lower": yhat - m_pi, "PI upper": yhat + m_pi,
                      "each x inside its data range?": inside}, dtype=object)


def dummies(values, base: str, prefix: str = "") -> pd.DataFrame:
    """0/1 columns for every category EXCEPT `base`: k categories need
    k - 1 dummies. Including all k with an intercept is the dummy-variable
    trap (the columns add to the intercept's column of 1s)."""
    s = pd.Series(values)
    cats = [c for c in pd.unique(s) if c != base]
    if base not in set(s):
        raise ValueError(f"base category {base!r} does not occur in the data")
    return pd.DataFrame({f"{prefix}{c}": (s == c).astype(int) for c in sorted(cats)},
                        index=s.index)


# ---------------------------------------------------------------------------
# Multicollinearity
# ---------------------------------------------------------------------------

def vif_table(X) -> pd.DataFrame:
    """Variance inflation factor for each x: regress it on all the OTHER
    x's (an "auxiliary regression"), then VIF = 1 / (1 - R^2). Excel has no
    VIF button; it takes one auxiliary regression per x."""
    X = pd.DataFrame(X).astype(float)
    rows = {}
    for v in X.columns:
        aux = multiple_regression(X.drop(columns=v), X[v])
        rows[v] = {"R^2 on the other x's": aux["R2"], "VIF": 1 / (1 - aux["R2"])}
    return pd.DataFrame(rows).T


def correlation_with(X, y) -> pd.Series:
    X = pd.DataFrame(X).astype(float)
    y = pd.Series(np.asarray(y, dtype=float), index=X.index)
    return X.apply(lambda c: np.corrcoef(c, y)[0, 1])


# ---------------------------------------------------------------------------
# Model building
# ---------------------------------------------------------------------------

def stepwise(X, y, alpha_enter: float = 0.05, alpha_remove: float = 0.05,
             forward_only: bool = False, max_steps: int = 50) -> pd.DataFrame:
    """The textbook's general stepwise regression. At each step, the x that
    would have the smallest p-value if added enters, provided that p-value
    is at most `alpha_enter`; then any x in the model whose p-value now
    exceeds `alpha_remove` leaves. Returns one row per step."""
    X = pd.DataFrame(X).astype(float)
    inside, log = [], []
    for step in range(1, max_steps + 1):
        best, best_p = None, 1.0
        for v in X.columns:
            if v in inside:
                continue
            p = multiple_regression(X[inside + [v]], y)["p"][v]
            if p < best_p:
                best, best_p = v, p
        if best is None or best_p > alpha_enter:
            break
        inside.append(best)
        fit = multiple_regression(X[inside], y)
        log.append({"step": step, "action": f"enter {best}", "p-value": best_p,
                    "model": " + ".join(inside), "adjusted R^2": fit["adj_R2"]})
        if not forward_only:
            worst = fit["p"].drop("Intercept").idxmax()
            if fit["p"][worst] > alpha_remove and worst != best:
                p_worst = float(fit["p"][worst])
                inside.remove(worst)
                fit = multiple_regression(X[inside], y)
                log.append({"step": step, "action": f"remove {worst}",
                            "p-value": p_worst,
                            "model": " + ".join(inside), "adjusted R^2": fit["adj_R2"]})
    return pd.DataFrame(log, columns=["step", "action", "p-value", "model", "adjusted R^2"])


def best_subsets(X, y) -> pd.DataFrame:
    """Every one of the 2^k - 1 models, with R^2, adjusted R^2 and s_e,
    best adjusted R^2 first."""
    X = pd.DataFrame(X).astype(float)
    rows = []
    for size in range(1, X.shape[1] + 1):
        for combo in combinations(X.columns, size):
            f = multiple_regression(X[list(combo)], y)
            rows.append({"model": " + ".join(combo), "k": size, "R^2": f["R2"],
                         "adjusted R^2": f["adj_R2"], "s_e": f["se"]})
    return (pd.DataFrame(rows).sort_values("adjusted R^2", ascending=False)
            .reset_index(drop=True))


def loocv_rmse(X, y) -> float:
    """Leave-one-out prediction error: fit the model n times, each time
    leaving one observation out and predicting it. The root mean squared
    error of those n out-of-sample predictions is an honest measure of how
    well the model predicts data it has not seen."""
    X, y = _design(X, y)
    errs = []
    for i in range(len(y)):
        keep = np.arange(len(y)) != i
        f = multiple_regression(X[keep], y[keep])
        a = np.concatenate([[1.0], X.iloc[i].to_numpy()])
        errs.append(y.iloc[i] - a @ f["b"].to_numpy())
    return float(np.sqrt(np.mean(np.square(errs))))


def simulate_noise_selection(n: int = 25, k: int = 10, reps: int = 500,
                             alpha: float = 0.05, seed: int = 20261119) -> pd.Series:
    """y and k candidate x's are all independent random noise, so the right
    model has no x's at all. Run forward stepwise at `alpha` on each of
    `reps` data sets and count how often it 'finds' something; also report
    the R^2 and adjusted R^2 of the model with all k noise x's."""
    rng = np.random.default_rng(seed)
    found, r2s, adj = 0, [], []
    for _ in range(reps):
        X = pd.DataFrame(rng.normal(size=(n, k)), columns=[f"x{j + 1}" for j in range(k)])
        y = rng.normal(size=n)
        steps = stepwise(X, y, alpha_enter=alpha, forward_only=True)
        found += len(steps) > 0
        f = multiple_regression(X, y)
        r2s.append(f["R2"])
        adj.append(f["adj_R2"])
    return pd.Series({"observations": n, "noise x's": k, "simulated data sets": reps,
                      "share where stepwise selects at least one x": found / reps,
                      "mean R^2 with all noise x's": float(np.mean(r2s)),
                      "mean adjusted R^2 with all noise x's": float(np.mean(adj))})


# ---------------------------------------------------------------------------
# Textbook data (Donnelly, Business Statistics, Chapter 15), typed in
# ---------------------------------------------------------------------------

def camry() -> pd.DataFrame:
    """Twenty used Toyota Camrys: asking price, mileage, age in years, the
    seller's age, and condition (Excellent, Good, Poor)."""
    return pd.DataFrame({
        "price": [27995, 22500, 21490, 20400, 19495, 18700, 15995, 15000, 13990, 13900,
                  13899, 13500, 12999, 12500, 11600, 11400, 11295, 9995, 9995, 9600],
        "mileage": [52438, 30815, 18260, 36504, 23781, 33796, 51706, 78251, 44692, 59060,
                    62330, 86137, 53969, 54718, 50366, 64567, 69953, 92367, 78880, 55512],
        "age": [2, 7, 5, 3, 3, 7, 3, 5, 4, 5, 4, 4, 5, 9, 5, 7, 4, 6, 8, 8],
        "seller_age": [52, 49, 26, 24, 33, 40, 48, 59, 36, 31,
                       42, 21, 38, 43, 62, 55, 37, 39, 40, 57],
        "condition": ["Excellent", "Excellent", "Good", "Good", "Excellent", "Good", "Good",
                      "Good", "Poor", "Good", "Poor", "Good", "Good", "Good", "Poor",
                      "Good", "Good", "Good", "Poor", "Good"],
    }, index=pd.RangeIndex(1, 21, name="car"))


def hot_dogs() -> pd.DataFrame:
    """Twelve days of hot dog sales at a stand: demand, high temperature,
    price, and weekday (1) or weekend (0)."""
    rows = [(144, 73, 1.00, 1), (90, 64, 1.00, 0), (108, 73, 1.00, 1), (120, 82, 1.00, 1),
            (54, 45, 1.20, 0), (69, 54, 1.20, 1), (126, 86, 1.20, 1), (99, 70, 1.20, 0),
            (48, 73, 1.50, 0), (33, 66, 1.50, 0), (90, 75, 1.50, 1), (81, 61, 1.50, 1)]
    return pd.DataFrame(rows, columns=["demand", "temperature", "price", "weekday"],
                        index=pd.RangeIndex(1, 13, name="day"))


def shoes() -> pd.DataFrame:
    """Eight men: weight (pounds) and right and left shoe sizes."""
    return pd.DataFrame({"weight": [160, 168, 172, 185, 188, 196, 200, 204],
                         "right": [9, 8, 10.5, 10, 11, 11, 12, 12],
                         "left": [9, 8, 10.5, 10, 11.5, 11, 12, 12]},
                        index=pd.RangeIndex(1, 9, name="man"))


def activations() -> pd.DataFrame:
    """Twenty-five Verizon employees: phone activations last week, years of
    experience, gender (1 = female), performance rating, age, weekly salary."""
    return pd.DataFrame({
        "act": [19, 20, 20, 22, 23, 24, 24, 25, 26, 27, 27, 27, 29, 29, 30,
                32, 33, 33, 35, 36, 36, 36, 38, 40, 40],
        "exp": [1, 7, 2, 5, 1, 5, 4, 3, 4, 6, 4, 7, 2, 6, 6, 2, 8, 6, 8, 6, 5, 5, 7, 10, 9],
        "gend": [0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 1, 1, 1, 1, 1, 1, 1, 0, 1],
        "perf": [80, 76, 82, 82, 80, 62, 77, 78, 85, 71, 87, 74, 75, 83, 81,
                 80, 94, 85, 92, 88, 92, 85, 92, 90, 96],
        "age": [27, 32, 46, 35, 41, 25, 22, 41, 53, 39, 29, 33, 31, 38, 44,
                21, 47, 40, 35, 39, 41, 34, 28, 40, 32],
        "salary": [810, 720, 960, 750, 850, 680, 800, 730, 900, 770, 1000, 720, 780,
                   930, 890, 800, 1040, 960, 1120, 910, 1200, 1000, 1170, 1100, 1300],
    }, index=pd.RangeIndex(1, 26, name="employee"))


def airfare() -> pd.DataFrame:
    """Thirty round-trip fares between Chicago and London (Chapter 11 data,
    used in Week 10): five per airline in each direction."""
    return pd.DataFrame({
        "fare": [1063, 1299, 995, 1299, 1406, 1314, 1493, 1443, 1577, 1314,
                 1442, 1413, 1063, 1442, 1575, 1015, 856, 802, 850, 935,
                 1374, 977, 1043, 1070, 1428, 1603, 1531, 1079, 807, 870],
        "airline": (["United"] * 5 + ["Air France"] * 5 + ["British Airways"] * 5) * 2,
        "route": ["Chicago-London"] * 15 + ["London-Chicago"] * 15,
    })


# ---------------------------------------------------------------------------
# Reference tables
# ---------------------------------------------------------------------------

def excel_output_map() -> pd.DataFrame:
    rows = [
        ("Multiple R", "sqrt(R^2)", "always positive; with several x's it has no sign to read"),
        ("R Square", "SSR / SST", "never falls when an x is added, even pure noise"),
        ("Adjusted R Square", "1 - (SSE/(n-k-1)) / (SST/(n-1))", "can fall when an x is added; use it to compare models"),
        ("Standard Error (top block)", "s_e = sqrt(SSE/(n-k-1))", "typical size of a residual, in y's units"),
        ("ANOVA: df", "k, n - k - 1, n - 1", "k = number of x's"),
        ("ANOVA: F", "MSR / MSE", "tests ALL slopes = 0 at once"),
        ("Significance F", "p-value of that F test", "small: at least one x is related to y"),
        ("Coefficients (x rows)", "b1, ..., bk", "each one HOLDING THE OTHER x's FIXED"),
        ("Standard Error (x rows)", "s_b for that coefficient", "NOT s_e"),
        ("t Stat, P-value (x rows)", "b / s_b, two-tailed, n - k - 1 df", "tests one coefficient, given the others"),
        ("Lower 95% / Upper 95%", "b -/+ t * s_b", "confidence interval for that coefficient"),
    ]
    return pd.DataFrame(rows, columns=["Excel label", "what it is", "note"]).set_index("Excel label")


def regression_crosswalk() -> pd.DataFrame:
    rows = [
        ("the whole regression", "Data > Data Analysis > Regression",
         "x's in ADJACENT columns; select headers and tick Labels"),
        ("coefficients only", "=LINEST(ys, xs, TRUE, TRUE)", "returns them in REVERSE column order"),
        ("prediction y-hat", "=b0 + b1*x1 + ... (cell references)", "or =TREND(ys, xs, new_xs)"),
        ("partial F test", "two regressions; F = ((SSE_r - SSE_f)/q) / (SSE_f/(n-k-1))",
         "p-value =F.DIST.RT(F, q, n-k-1)"),
        ("VIF for x_j", "regress x_j on the other x's; =1/(1-R Square)", "one auxiliary regression per x"),
        ("dummy variable", '=IF(C2="Good", 1, 0)', "k categories need k - 1 dummies"),
        ("interaction", "=B2*C2 in a new column", "include both original columns too"),
        ("t critical for 95% intervals", "=T.INV.2T(0.05, n-k-1)", ""),
        ("p-value of F", "=F.DIST.RT(F, k, n-k-1)", "Significance F"),
    ]
    return pd.DataFrame(rows, columns=["task", "Excel", "note"]).set_index("task")
