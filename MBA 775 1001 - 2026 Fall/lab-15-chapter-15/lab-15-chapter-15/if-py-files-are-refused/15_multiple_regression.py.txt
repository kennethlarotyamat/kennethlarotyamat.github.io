"""MBA 775 - Chapter 15: Multiple Regression and Model Building

Run this and read the output. Nothing here needs editing to work.

    python 15_multiple_regression.py

Each coefficient in a multiple regression answers "how does y differ with
this x, HOLDING THE OTHER x's FIXED?" Which other x's are in the model
changes the answer.

What the script does, in order:

    1. The Camry model          price on mileage and age, Excel's SUMMARY OUTPUT
    2. Prediction               confidence and prediction intervals, no add-in
    3. Adjusted R-squared       adding the seller's age
    4. Dummy variables          condition, and the partial F test
    5. Holding constant         the faculty pay gap with and without rank
    6. Regression is ANOVA      Week 10's airfare tests as regressions
    7. Multicollinearity        shoe sizes and VIF; the Verizon data
    8. Model building           stepwise, best subsets, and leave-one-out
    9. Selection on noise       how often stepwise "finds" something in nothing
   10. Fifty states             a variable that does not earn its place

Data: big9_faculty_1999.csv and state_hpi_ur_pop.csv (in this folder or in
data/). Other data are typed in from the textbook (Donnelly, Chapter 15)
inside _mreg.py.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _course import banner, find_data                                    # noqa: E402
from _mreg import (multiple_regression, summary_output, coefficient_table,  # noqa: E402
                   partial_f_test, predict_at, dummies, vif_table,
                   correlation_with, stepwise, best_subsets, loocv_rmse,
                   simulate_noise_selection, camry, shoes, activations,
                   airfare, excel_output_map)

np.seterr(all="ignore")
pd.set_option("display.width", 120)
pd.set_option("display.max_columns", 20)
pd.set_option("display.max_colwidth", 70)


def show(series):
    """Print a result, one line per item."""
    for k, v in series.items():
        if isinstance(v, (float, np.floating)):
            v = (f"{v:,.0f}" if float(v).is_integer() and abs(v) >= 1
                 else f"{v:,.4f}")
        print(f"    {k:<44} {v}")


# ===========================================================================
banner("1. THE CAMRY MODEL: asking price on mileage and age (n = 20)")
# ===========================================================================

cars = camry()
cam = multiple_regression(cars[["mileage", "age"]], cars["price"])
for name, block in summary_output(cam).items():
    print(f"  {name}")
    print(block.round(6).to_string(na_rep=""), "\n")
b = cam["b"]
print(f"  y-hat = {b['Intercept']:,.2f} {b['mileage']:+.5f} mileage {b['age']:+.2f} age")
print(f"""
  Among cars OF THE SAME AGE, each extra 1,000 miles is associated with an
  asking price about ${-1000 * b['mileage']:,.0f} lower. Among cars WITH THE SAME
  MILEAGE, each extra year: about ${-b['age']:,.0f} lower. Observational data:
  "associated with", not "causes".
""")
d = b["mileage"] * 9000 + b["age"] * 1
print(f"  Comparing a 5-year-old car with 45,000 miles to a 4-year-old one with")
print(f"  36,000: change in y-hat = b1(9,000) + b2(1) = {d:,.2f}. The intercept cancels.")
print()
print(excel_output_map().to_string())


# ===========================================================================
banner("2. PREDICTION: 76,320 miles, 6 years old")
# ===========================================================================

show(predict_at(cam, {"mileage": 76320, "age": 6}))
print("""
  The confidence interval is for the AVERAGE price of all such cars; the
  prediction interval is for ONE car. Excel's tool prints neither. Shortcut:
  regress price on (mileage - 76320) and (age - 6); the intercept row is the
  prediction and its confidence interval.""")


# ===========================================================================
banner("3. ADJUSTED R-SQUARED: adding the seller's age")
# ===========================================================================

cam_s = multiple_regression(cars[["mileage", "age", "seller_age"]], cars["price"])
print(pd.DataFrame({"mileage + age": [cam["R2"], cam["adj_R2"], cam["se"]],
                    "+ seller age": [cam_s["R2"], cam_s["adj_R2"], cam_s["se"]]},
                   index=["R-squared", "adjusted R-squared", "s_e"]).round(4).to_string())
ct = coefficient_table(cam_s)
print(f"\n  seller age: p = {cam_s['p']['seller_age']:.3f}, 95% CI "
      f"{ct.loc['seller_age', 'Lower 95%']:,.0f} to {ct.loc['seller_age', 'Upper 95%']:,.0f} dollars per year")
print("  R-squared rose; adjusted R-squared fell. No evidence of a relationship --")
print("  which is not evidence of none.")


# ===========================================================================
banner("4. DUMMY VARIABLES: condition (base = Excellent) and the partial F test")
# ===========================================================================

cond = dummies(cars["condition"], base="Excellent")
camc = multiple_regression(pd.concat([cars[["mileage", "age"]], cond], axis=1), cars["price"])
print(coefficient_table(camc).round(4).to_string())
print(f"\n  adjusted R-squared {cam['adj_R2']:.4f} -> {camc['adj_R2']:.4f}")
print(f"  mileage coefficient {cam['b']['mileage']:.4f} -> {camc['b']['mileage']:.4f} "
      "once condition is held fixed\n")
print("  H0: beta_Good = beta_Poor = 0 (condition unrelated to price, given mileage and age)")
show(partial_f_test(camc, cam))


# ===========================================================================
banner("5. HOLDING CONSTANT: the faculty pay gap (215 professors, 1999)")
# ===========================================================================

fac = pd.read_csv(find_data("big9_faculty_1999.csv"))
female = (fac["sex"] == "Female").astype(int).rename("female")
ranks = dummies(fac["rank"], base="Assistant")
schools = dummies(fac["institution"], base=sorted(fac["institution"].unique())[0])
models = {"sex only": female.to_frame(),
          "+ rank": pd.concat([female, ranks], axis=1),
          "+ rank and university": pd.concat([female, ranks, schools], axis=1)}
rows = {}
for name, X in models.items():
    f = multiple_regression(X, fac["salary"])
    t = coefficient_table(f).loc["female"]
    rows[name] = {"female coefficient": t["Coefficients"], "p-value": t["P-value"],
                  "lower 95%": t["Lower 95%"], "upper 95%": t["Upper 95%"],
                  "adjusted R2": f["adj_R2"]}
print(pd.DataFrame(rows).T.round(3).to_string())
print()
print(pd.crosstab(fac["rank"], fac["sex"], normalize="columns").round(3).to_string())
print("""
  Three correct answers to three different questions. If promotion itself
  differs by sex, holding rank fixed hides part of the gap ("bad control").""")


# ===========================================================================
banner("6. REGRESSION IS ANOVA: Week 10's airfares")
# ===========================================================================

air = airfare()
airlines = dummies(air["airline"], base="British Airways")
route = dummies(air["route"], base="London-Chicago")
a1 = multiple_regression(airlines, air["fare"])
a2 = multiple_regression(pd.concat([airlines, route], axis=1), air["fare"])
pf = partial_f_test(a2, multiple_regression(route, air["fare"]))
print(f"  one-way ANOVA by airline     = overall F of fare on airline dummies: "
      f"F = {a1['F']:.4f}, p = {a1['p_F']:.4f}")
print(f"  randomized block ANOVA       = partial F for airlines, route held fixed: "
      f"F = {pf['F']:.4f}, p = {pf['p-value']:.4f}")
print()
print(coefficient_table(a2).round(2).to_string())


# ===========================================================================
banner("7. MULTICOLLINEARITY: shoe sizes, then the Verizon employees")
# ===========================================================================

sh = shoes()
s2 = multiple_regression(sh[["right", "left"]], sh["weight"])
s1 = multiple_regression(sh[["right"]], sh["weight"])
print(coefficient_table(s2).round(4).to_string())
print(f"\n  overall F p = {s2['p_F']:.4f}; right foot alone: slope {s1['b']['right']:.2f}, "
      f"p = {s1['p']['right']:.4f}")
print(vif_table(sh[["right", "left"]]).round(2).to_string(), "\n")
act = activations()
X_act = act.drop(columns="act")
print(pd.concat({"r with activations": correlation_with(X_act, act["act"]),
                 "VIF, all five": vif_table(X_act)["VIF"],
                 "VIF, no salary": vif_table(X_act.drop(columns="salary"))["VIF"]},
                axis=1).round(3).to_string())


# ===========================================================================
banner("8. MODEL BUILDING: stepwise, best subsets, leave-one-out (no salary)")
# ===========================================================================

X4 = X_act.drop(columns="salary")
print(stepwise(X4, act["act"]).round(4).to_string(index=False), "\n")
print(best_subsets(X4, act["act"]).head(6).round(4).to_string(), "\n")
cands = {"exp + perf": ["exp", "perf"], "exp + gend + perf": ["exp", "gend", "perf"],
         "all five": list(X_act.columns), "salary only": ["salary"]}
print(pd.DataFrame({k: {"adjusted R2": multiple_regression(act[v], act["act"])["adj_R2"],
                        "s_e": multiple_regression(act[v], act["act"])["se"],
                        "leave-one-out RMSE": loocv_rmse(act[v], act["act"])}
                    for k, v in cands.items()}).T.round(3).to_string())
print("""
  Every model predicts left-out employees worse than its s_e suggests, and
  the highest adjusted R-squared is not the best predictor.""")


# ===========================================================================
banner("9. SELECTION ON NOISE: y and ten x's that are all random")
# ===========================================================================

show(simulate_noise_selection(n=25, k=10, reps=500))


# ===========================================================================
banner("10. FIFTY STATES: does unemployment add anything to population growth?")
# ===========================================================================

states = pd.read_csv(find_data("state_hpi_ur_pop.csv"))
g1 = multiple_regression(states[["gPOP"]], states["gHPI"])
g2 = multiple_regression(states[["gPOP", "UR"]], states["gHPI"])
print(coefficient_table(g2).round(4).to_string())
print(f"\n  adjusted R-squared: gPOP alone {g1['adj_R2']:.4f}, with UR {g2['adj_R2']:.4f}")
print("""
  QUESTION TO ANSWER IN WRITING (one paragraph, your own words):
  A regional manager regresses each store's annual sales on 12 candidate
  variables for 30 stores, keeps the four with p < 0.05 after a stepwise
  search, and reports "these four factors drive sales; R-squared = 0.72."
  Name three reasons to doubt the claim, and say what you would do first
  to check it.
""")
