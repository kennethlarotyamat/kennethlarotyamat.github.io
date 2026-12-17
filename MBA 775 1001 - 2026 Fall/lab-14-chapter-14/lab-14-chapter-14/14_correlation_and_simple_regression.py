"""MBA 775 - Chapter 14: Correlation and Simple Linear Regression

Run this and read the output. Nothing here needs editing to work.

    python 14_correlation_and_simple_regression.py

A regression line fitted to a sample is an ESTIMATE. Its slope has a standard
error, a t-test and a confidence interval, just like the sample means of
Chapters 8-10, and the line predicts with two kinds of interval.

What the script does, in order:

    1. Correlation              the exam data (Table 14.2), r and its t-test
    2. Least squares            slope, intercept, b1 = r * sy / sx
    3. Partitioning             SST = SSR + SSE, R-squared, s_e
    4. Inference for the slope  t-test, confidence interval, one test not three
    5. Excel's SUMMARY OUTPUT   the same numbers in Excel's layout
    6. Prediction               confidence vs prediction intervals; extrapolation
    7. Fifty states             house price growth on population growth
    8. A non-example            house price growth on unemployment
    9. Anscombe's quartet       identical output, four different pictures
   10. Spurious regression      unrelated random walks; inflation and fed funds

Data: state_hpi_ur_pop.csv, cpi_inflation.csv and dff.csv (in this folder or
in data/). Other data are typed in from the textbook (Donnelly, Chapter 14).
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _course import banner, find_data                                  # noqa: E402
from _reg import (simple_regression, summary_output, slope_test,       # noqa: E402
                  slope_interval, correlation_test, interval_at,
                  durbin_watson, simulate_spurious_regressions,
                  anscombe_table, excel_output_map)

np.seterr(all="ignore")
pd.set_option("display.width", 120)
pd.set_option("display.max_columns", 20)
pd.set_option("display.max_colwidth", 70)


def show(series):
    """Print a result, one line per item."""
    for k, v in series.items():
        if isinstance(v, (float, np.floating)):
            v = (f"{v:,.0f}" if float(v).is_integer() and abs(v) >= 1
                 else f"{v:.4f}")
        print(f"    {k:<36} {v}")


HOURS = [3, 6, 4, 4, 3, 2]
GRADE = [86, 95, 92, 83, 78, 79]


# ===========================================================================
banner("1. CORRELATION: hours of study and exam grade (Table 14.2)")
# ===========================================================================

exam = simple_regression(HOURS, GRADE)
print(pd.DataFrame({"hours": HOURS, "grade": GRADE}).to_string(), "\n")
print(f"  r = {exam['r']:.4f}   (Excel: =CORREL(grades, hours))\n")
print("  H0: rho <= 0   H1: rho > 0   (direction chosen before seeing the data)\n")
show(correlation_test(exam, alternative="greater"))


# ===========================================================================
banner("2. LEAST SQUARES: the line that minimizes the squared residuals")
# ===========================================================================

print(f"  b1 = {exam['b1']:.4f}   b0 = {exam['b0']:.4f}")
print(f"  y-hat = {exam['b0']:.4f} + {exam['b1']:.4f} x")
print(f"  Check: b1 = r * sy / sx = {exam['r']:.4f} * {exam['sy']:.4f} / "
      f"{exam['sx']:.4f} = {exam['r'] * exam['sy'] / exam['sx']:.4f}")
print("""
  Each additional hour of study is ASSOCIATED WITH a grade about 4.18 points
  higher on average. These students chose their hours, so this is not a
  causal effect.""")
rev = simple_regression(GRADE, HOURS)
print(f"\n  Reverse regression (hours on grade): slope {rev['b1']:.4f}, "
      f"not 1/{exam['b1']:.4f} = {1 / exam['b1']:.4f}. Same r: {rev['r']:.4f}.")


# ===========================================================================
banner("3. PARTITIONING THE VARIATION: SST = SSR + SSE")
# ===========================================================================

print(f"  SST = {exam['SST']:.4f}   SSR = {exam['SSR']:.4f}   SSE = {exam['SSE']:.4f}")
print(f"  R-squared = SSR/SST = {exam['R2']:.4f} = r^2 = {exam['r'] ** 2:.4f}")
print(f"  s_e = sqrt(SSE/(n-2)) = {exam['se']:.4f}")
print("""
  The textbook's 'calculator friendly' SSE formula gives 74.62 here; the exact
  value above is 74.54. That formula subtracts large, nearly equal numbers and
  magnifies any rounding in b0 and b1.""")


# ===========================================================================
banner("4. INFERENCE FOR THE SLOPE")
# ===========================================================================

show(slope_test(exam))
print()
show(slope_interval(exam))
ct = correlation_test(exam)
print(f"""
  One test, three names:
    t for r              {ct['t']:.4f}   p = {ct['p-value']:.4f}
    t for the slope      {exam['t1']:.4f}   p = {exam['p1']:.4f}
    F = t^2              {exam['F']:.4f}   p = {exam['p_F']:.4f}""")


# ===========================================================================
banner("5. EXCEL'S SUMMARY OUTPUT, and what each line means")
# ===========================================================================

so = summary_output(exam, x_name="Hours")
for name, block in so.items():
    print(f"  {name}")
    print(block.round(6).to_string(na_rep=""), "\n")
print(excel_output_map().to_string())


# ===========================================================================
banner("6. PREDICTION: the mean of y, or one new y?")
# ===========================================================================

for x0 in (2, 3, exam["xbar"], 5):
    p = interval_at(exam, x0)
    print(f"  x = {x0:4.2f}: y-hat {p['predicted y']:6.2f}   "
          f"95% CI {p['CI lower']:6.2f} to {p['CI upper']:6.2f}   "
          f"95% PI {p['PI lower']:6.2f} to {p['PI upper']:6.2f}")
print(f"""
  Both intervals are narrowest at x-bar = {exam['xbar']:.3f}; the PI is always wider.
  Extrapolation: at 20 hours the line predicts {exam['b0'] + 20 * exam['b1']:.0f} points on a 100-point
  exam. The data run from 2 to 6 hours.""")


# ===========================================================================
banner("7. FIFTY STATES: ten-year house price growth on population growth")
# ===========================================================================

states = pd.read_csv(find_data("state_hpi_ur_pop.csv"))
sfit = simple_regression(states["gPOP"], states["gHPI"])
print(summary_output(sfit, x_name="gPOP")["Coefficients"].round(4).to_string(), "\n")
print(f"  r = {sfit['r']:.4f}   R-squared = {sfit['R2']:.4f}   s_e = {sfit['se']:.3f}\n")
nv = states.set_index("Member").loc["NV"]
print(f"  Nevada: population +{nv['gPOP']:.1f}%, house prices +{nv['gHPI']:.1f}%")
show(interval_at(sfit, nv["gPOP"]))
resid = states.assign(residual=sfit["residuals"]).set_index("Member")["residual"]
print("\n  Furthest below the line:", ", ".join(f"{k} {v:+.1f}" for k, v in resid.nsmallest(3).items()))
print("  Furthest above the line:", ", ".join(f"{k} {v:+.1f}" for k, v in resid.nlargest(3).items()))
print("  Durbin-Watson (states in alphabetical order, so no time pattern): "
      f"{durbin_watson(sfit['residuals']):.3f}")


# ===========================================================================
banner("8. A NON-EXAMPLE: house price growth on the unemployment rate")
# ===========================================================================

ufit = simple_regression(states["UR"], states["gHPI"])
show(slope_test(ufit))
ui = slope_interval(ufit)
print(f"\n  95% CI for the slope: {ui['lower']:.2f} to {ui['upper']:.2f}")
print("  No evidence of a linear relationship -- which is not evidence of none.")


# ===========================================================================
banner("9. ANSCOMBE'S QUARTET: one regression output, four data sets")
# ===========================================================================

print(anscombe_table().round(3).to_string())
print("""
  Identical numbers. Only data set I is a straight-line cloud: II is a curve,
  III has an outlier, IV is one point. Plot the data and the residuals.""")


# ===========================================================================
banner("10. SPURIOUS REGRESSION: when 'significant' means nothing")
# ===========================================================================

show(simulate_spurious_regressions(n=200, reps=2_000))
cpi = pd.read_csv(find_data("cpi_inflation.csv"), parse_dates=["date"]).dropna()
dff = pd.read_csv(find_data("dff.csv"), parse_dates=["date"]).set_index("date")
ff = dff["federal_funds_rate"].resample("MS").mean()
ts = cpi.set_index("date")[["inflation"]].join(ff.rename("fed_funds")).dropna()
ts["fed_funds_3m_later"] = ts["fed_funds"].shift(-3)
ts = ts.dropna()
tfit = simple_regression(100 * ts["inflation"], ts["fed_funds_3m_later"])
print(f"""
  Fed funds rate 3 months ahead on 12-month inflation, {ts.index.min():%Y-%m} to {ts.index.max():%Y-%m}:
    slope {tfit['b1']:.3f}   t = {tfit['t1']:.1f}   R-squared = {tfit['R2']:.3f}
    Durbin-Watson = {durbin_watson(tfit['residuals']):.3f}   (2 = independent residuals)

  The t-statistic assumes independent errors. With a Durbin-Watson this close
  to zero, it is badly overstated.

  QUESTION TO ANSWER IN WRITING (one paragraph, your own words):
  A store manager regresses the store's monthly sales on its monthly
  advertising spend over the last 36 months and reports "R-squared = 0.81,
  p < 0.001, so every extra $1,000 of advertising adds $6,400 in sales."
  Name three reasons this conclusion may not hold, and say what you would
  check or change first.
""")
