"""Forecast from docs/prereg-renewal-2.md: freeze three rankers once, score each 2027 renewal at
its date minus 90 days into an append-only ledger, and grade the ledger once outcomes land.

    uv run python analysis/forecast.py freeze   # once, on the 2026-12-07 pull; refuses to refit
    uv run python analysis/forecast.py score    # every refresh: append newly due cohorts
    uv run python analysis/forecast.py verify   # every refresh: ledger rows in git HEAD unchanged
    uv run python analysis/forecast.py grade    # every refresh: forecast.md and the site block
    uv run python analysis/forecast.py --check  # self-check only (CI)
"""

import argparse
import hashlib
import io
import json
import pickle
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits

from renewal import FEATURES, auc, capture, design, fit_logistic

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "forecast"
LEDGER = DIR / "ledger.csv"
SEED, BOOT = 7, 2000
VERDICT_ON = date(2028, 2, 1)
GRADE_LAG = timedelta(days=90)
GBM_PARAMS = dict(learning_rate=0.05, max_iter=300, max_leaf_nodes=15, min_samples_leaf=200,
                  l2_regularization=1.0, early_stopping=False, random_state=7,
                  categorical_features="from_dtype")
LEDGER_COLS = ["license_nbr", "industry", "due_date", "features_as_of", "scored_on",
               "p_logistic", "p_gbm", "rule_score", "tie"]


def tie(license_nbr: pd.Series) -> np.ndarray:
    """Fixed tie-break in [0, 1) from the license number, independent of row order."""
    return np.array([int(hashlib.sha256(s.encode()).hexdigest()[:12], 16) / 16**12 for s in license_nbr])


def as_cat(df: pd.DataFrame, levels: dict) -> pd.DataFrame:
    # every feature categorical with the training levels; an unseen level becomes missing
    return pd.DataFrame({f: pd.Categorical(df[f].astype(str), categories=levels[f]) for f in FEATURES})


def fit_all(tr: pd.DataFrame) -> dict:
    y = tr.not_renewed.to_numpy(float)
    levels = {f: sorted(tr[f].astype(str).unique()) for f in FEATURES}
    gbm = HistGradientBoostingClassifier(**GBM_PARAMS).fit(as_cat(tr, levels), y)
    return {"levels": levels, "beta": fit_logistic(design(tr, levels), y).tolist(), "gbm": gbm,
            "ind_rate": tr.groupby("industry").not_renewed.mean().to_dict(),
            "bor_rate": tr.groupby("borough").not_renewed.mean().to_dict(), "overall": float(y.mean())}


def predict(m: dict, df: pd.DataFrame) -> pd.DataFrame:
    z = design(df, m["levels"]) @ np.array(m["beta"])
    rule = (df.industry.map(m["ind_rate"]).fillna(m["overall"]).to_numpy()
            + 1e-6 * df.borough.map(m["bor_rate"]).fillna(m["overall"]).to_numpy())
    return pd.DataFrame({"p_logistic": 1 / (1 + np.exp(-z)),
                         "p_gbm": m["gbm"].predict_proba(as_cat(df, m["levels"]))[:, 1],
                         "rule_score": rule, "tie": tie(df.license_nbr)}, index=df.index)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_cohort(db: str) -> tuple[pd.DataFrame, date]:
    con = duckdb.connect(db, read_only=True)
    df = con.sql("select * from main_marts.mart_renewal_cohort order by split, industry, license_nbr").df()
    pulled = con.sql("select max(pulled_on) from main_intermediate.int_license_spells").fetchall()[0][0]
    for c in ("due_date", "features_as_of"):
        df[c] = pd.to_datetime(df[c]).dt.date
    return df, pd.Timestamp(pulled).date()


def load_model() -> dict:
    man = json.loads((DIR / "manifest.json").read_text())
    for name, h in man["sha256"].items():
        assert sha(DIR / name) == h, f"forecast/{name} does not match its recorded hash"
    m = json.loads((DIR / "logistic_rule.json").read_text())
    m["gbm"] = pickle.loads((DIR / "gbm.pkl").read_bytes())
    return m


def freeze(df: pd.DataFrame, pulled: date):
    if (DIR / "manifest.json").exists():
        sys.exit("forecast/ is already frozen; addendum 2 fits once and never refits")
    tr = df[(df.split == "test")].dropna(subset=["not_renewed"]).reset_index(drop=True)
    m = fit_all(tr)
    DIR.mkdir(exist_ok=True)
    (DIR / "gbm.pkl").write_bytes(pickle.dumps(m.pop("gbm")))
    (DIR / "logistic_rule.json").write_text(json.dumps(m, indent=1, sort_keys=True))
    (DIR / "manifest.json").write_text(json.dumps({
        "frozen_on_pull": str(pulled), "training_rows": len(tr),
        "training_nonrenewal": round(float(tr.not_renewed.mean()), 4),
        "sklearn": sklearn.__version__, "gbm_params": GBM_PARAMS,
        "sha256": {n: sha(DIR / n) for n in ("gbm.pkl", "logistic_rule.json")}}, indent=1))
    print(f"froze 3 rankers on {len(tr):,} renewals from the {pulled} pull")


def score(df: pd.DataFrame, pulled: date):
    m = load_model()
    led = read_ledger()
    done = set(zip(led.industry, led.due_date))
    fc = df[df.split == "forecast"]
    due = fc[[(d - timedelta(days=90)) <= pulled and (i, d) not in done
              for i, d in zip(fc.industry, fc.due_date)]].reset_index(drop=True)
    if due.empty:
        print("score: nothing newly due")
        return
    new = pd.concat([due[["license_nbr", "industry", "due_date", "features_as_of"]]
                     .assign(scored_on=pulled), predict(m, due)], axis=1)[LEDGER_COLS]
    (pd.concat([led, new]) if len(led) else new).to_csv(LEDGER, index=False, float_format="%.6f")
    print(f"score: appended {len(new):,} licenses due "
          + ", ".join(sorted({str(d) for d in new.due_date})))


def read_ledger(text: str | None = None) -> pd.DataFrame:
    if text is None and not LEDGER.exists():
        return pd.DataFrame(columns=LEDGER_COLS)
    led = pd.read_csv(io.StringIO(text) if text is not None else LEDGER, dtype={"license_nbr": str})
    for c in ("due_date", "features_as_of", "scored_on"):
        led[c] = pd.to_datetime(led[c]).dt.date
    return led


def changed_rows(old: pd.DataFrame, new: pd.DataFrame) -> int:
    """Rows of the old ledger that are missing or different in the new one."""
    key = ["license_nbr", "due_date"]
    j = old.merge(new, on=key, how="left", suffixes=("", "_new"), indicator=True)
    gone = (j._merge != "both").sum()
    diff = sum((j[c].astype(str) != j[f"{c}_new"].astype(str))[j._merge == "both"].sum()
               for c in LEDGER_COLS if c not in key)
    return int(gone + diff)


def verify():
    r = subprocess.run(["git", "show", "HEAD:forecast/ledger.csv"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        print("verify: no committed ledger yet")
        return
    n = changed_rows(read_ledger(r.stdout), read_ledger())
    assert n == 0, f"{n} committed ledger rows were changed or removed; the ledger is append-only"
    print("verify: committed ledger rows unchanged")


def boot_diff(a, b, t, y, share=0.10):
    rng = np.random.default_rng(SEED)
    d = []
    for _ in range(BOOT):
        i = rng.integers(0, len(y), len(y))
        d.append(capture(a[i], t[i], y[i], share) - capture(b[i], t[i], y[i], share))
    return [float(q) for q in np.quantile(d, [.025, .975])]


def calib(p, y):
    z = np.log(p / (1 - p))
    slope = float(fit_logistic(np.column_stack([np.ones_like(z), z]), y, ridge=0)[1])
    gap = float(p.mean() - y.mean())
    return gap, slope, abs(gap) <= 0.03 and 0.8 <= slope <= 1.25


def evaluate(g: pd.DataFrame, boot=True) -> dict:
    y, t = g.not_renewed.to_numpy(float), g.tie.to_numpy()
    s = {"logistic": g.p_logistic.to_numpy(), "gbm": g.p_gbm.to_numpy(), "rule": g.rule_score.to_numpy()}
    out = {"n": len(g), "nonrenew": float(y.mean())}
    for k, v in s.items():
        for sh in (5, 10, 20):
            out[f"{k}_{sh}"] = capture(v, t, y, sh / 100)
        out[f"auc_{k}"] = auc(v, y)
    for k in ("logistic", "gbm"):
        out[f"brier_{k}"] = float(np.mean((s[k] - y) ** 2))
        out[f"gap_{k}"], out[f"slope_{k}"], out[f"calib_ok_{k}"] = calib(s[k], y)
    if boot:
        out["a_lo"], out["a_hi"] = boot_diff(s["logistic"], s["rule"], t, y)
        out["b_lo"], out["b_hi"] = boot_diff(s["gbm"], s["logistic"], t, y)
        a = out["logistic_10"] - out["rule_10"]
        out["verdict_a"] = ("model" if a >= 0.05 and out["a_lo"] > 0 and out["calib_ok_logistic"]
                            else "rule" if out["rule_10"] >= 0.20 else "neither")
        b = out["gbm_10"] - out["logistic_10"]
        out["verdict_b"] = ("switch" if b >= 0.02 and out["b_lo"] > 0 and out["calib_ok_gbm"] else "keep")
    return out


def grade(df: pd.DataFrame, pulled: date) -> dict:
    led = read_ledger()
    fc = df[df.split == "forecast"][["license_nbr", "due_date", "not_renewed"]]
    sched = (df[df.split == "forecast"].groupby(["industry", "due_date"]).size()
             .rename("cohort").reset_index().sort_values("due_date"))
    scored = led.groupby(["industry", "due_date"]).agg(scored=("license_nbr", "size"),
                                                        scored_on=("scored_on", "min")).reset_index()
    sched = sched.merge(scored, on=["industry", "due_date"], how="left")
    rows = []
    for r in sched.itertuples():
        st = ("late, not graded" if pd.notna(r.scored_on) and r.scored_on > r.due_date
              else "not yet scored" if pd.isna(r.scored_on)
              else "graded" if pulled >= r.due_date + GRADE_LAG else "scored, waiting")
        rows.append({"industry": r.industry, "due": str(r.due_date), "cohort": int(r.cohort),
                     "scored": None if pd.isna(r.scored) else int(r.scored),
                     "scored_on": None if pd.isna(r.scored_on) else str(r.scored_on),
                     "score_from": str(r.due_date - timedelta(days=90)),
                     "grade_from": str(r.due_date + GRADE_LAG), "status": st})
    graded_dates = {(x["industry"], x["due"]) for x in rows if x["status"] == "graded"}
    g = led[[(i, str(d)) in graded_dates for i, d in zip(led.industry, led.due_date)]]
    g = g.merge(fc, on=["license_nbr", "due_date"], how="left", indicator=True)
    out = {"pulled": str(pulled), "verdict_on": str(VERDICT_ON), "schedule": rows,
           "dropped_gone": int((g._merge == "left_only").sum()),
           "unresolved": int(((g._merge == "both") & g.not_renewed.isna()).sum())}
    g = g[g._merge == "both"].dropna(subset=["not_renewed"])
    if len(g) and g.not_renewed.nunique() == 2:
        out["interim"] = {k: v for k, v in evaluate(g, boot=pulled >= VERDICT_ON).items()}
        out["final"] = pulled >= VERDICT_ON
    return out


def exploratory(df: pd.DataFrame) -> dict:
    """Post hoc: the challenger on the spent addendum 1 split. Decides nothing."""
    tr = df[df.split == "train"].dropna(subset=["not_renewed"]).reset_index(drop=True)
    te = df[df.split == "test"].dropna(subset=["not_renewed"]).reset_index(drop=True)
    p = predict(fit_all(tr), te)
    return evaluate(pd.concat([te[["not_renewed"]], p], axis=1), boot=False) | {"n_train": len(tr)}


def pct(x):
    return f"{x * 100:.1f}%"


def write(res: dict, exp: dict, man: dict):
    sch = res["schedule"]
    n_scored = sum(x["scored"] or 0 for x in sch)
    lines = [
        "# 2027 renewal forecast (docs/prereg-renewal-2.md)", "",
        f"Three rankers were frozen on the {man['frozen_on_pull']} pull from {man['training_rows']:,} "
        f"resolved 2025-26 renewals ({pct(man['training_nonrenewal'])} not renewed): the type rule, "
        "the addendum 1 logistic model, and a gradient-boosted challenger. Their file hashes are in "
        "`forecast/manifest.json`; the refresh checks them before every use.", "",
        f"Latest pull: {res['pulled']}. Licenses scored so far: {n_scored:,}. "
        f"The verdicts are due at the first refresh on or after {res['verdict_on']}.", "",
        "| Type | Due | Cohort now | Scored | Scored on | Scored from | Graded from | Status |",
        "|---|---|---|---|---|---|---|---|",
        *[f"| {x['industry']} | {x['due']} | {x['cohort']:,} | {x['scored'] or '-'} | {x['scored_on'] or '-'} "
          f"| {x['score_from']} | {x['grade_from']} | {x['status']} |" for x in sch], "",
    ]
    if "interim" in res:
        r = res["interim"]
        lines += [f"## {'Result' if res['final'] else 'Interim, descriptive'}: {r['n']:,} graded renewals, "
                  f"{pct(r['nonrenew'])} not renewed", "",
                  "| Contact the top | Rule | Logistic | Boosted |", "|---|---|---|---|",
                  *[f"| {s}% | {pct(r[f'rule_{s}'])} | {pct(r[f'logistic_{s}'])} | {pct(r[f'gbm_{s}'])} |"
                    for s in (5, 10, 20)], ""]
        if res["final"]:
            lines += [f"Verdict A: {r['verdict_a']}. Verdict B: {r['verdict_b']}.", ""]
    else:
        lines += ["No due date has reached its grading date, so there is no forecast result yet.", ""]
    lines += [
        "## Exploratory, post hoc: the challenger on the spent addendum 1 split", "",
        f"Fit on {exp['n_train']:,} 2023-24 renewals, scored on {exp['n']:,} 2025-26 renewals that "
        "were already seen. This decides nothing; it is here so the challenger is not a black box. "
        "Ties are broken by a hash of the license number here, so the logistic figures can differ from "
        "addendum 1's by a tenth of a point.", "",
        "| Contact the top | Rule | Logistic | Boosted |", "|---|---|---|---|",
        *[f"| {s}% | {pct(exp[f'rule_{s}'])} | {pct(exp[f'logistic_{s}'])} | {pct(exp[f'gbm_{s}'])} |"
          for s in (5, 10, 20)], "",
        f"AUC: rule {exp['auc_rule']:.3f}, logistic {exp['auc_logistic']:.3f}, boosted {exp['auc_gbm']:.3f}. "
        f"Brier: logistic {exp['brier_logistic']:.4f}, boosted {exp['brier_gbm']:.4f}. Calibration slope: "
        f"logistic {exp['slope_logistic']:.2f}, boosted {exp['slope_gbm']:.2f}.", "",
    ]
    (ROOT / "analysis" / "forecast.md").write_text("\n".join(lines))
    site = ROOT / "site" / "data" / "site.json"
    data = json.loads(site.read_text())
    keep = ("rule_10", "logistic_10", "gbm_10", "n", "nonrenew", "verdict_a", "verdict_b")
    data["forecast"] = {"pulled": res["pulled"], "verdict_on": res["verdict_on"],
                        "frozen_on": man["frozen_on_pull"], "training_rows": man["training_rows"],
                        "schedule": [x for x in sch if x["cohort"] >= 150],
                        "types_total": len(sch), "scored": n_scored,
                        "result": {k: v for k, v in res.get("interim", {}).items() if k in keep} or None,
                        "final": res.get("final", False)}
    site.write_text(json.dumps(data, separators=(",", ":"), default=float))
    print("wrote analysis/forecast.md and the forecast block of site/data/site.json")


def self_check():
    led = pd.DataFrame({"license_nbr": ["1", "2"], "industry": ["a", "a"], "due_date": [date(2027, 1, 1)] * 2,
                        "features_as_of": [date(2026, 10, 3)] * 2, "scored_on": [date(2026, 12, 7)] * 2,
                        "p_logistic": [.1, .2], "p_gbm": [.1, .2], "rule_score": [.3, .3], "tie": [.5, .6]})
    assert changed_rows(led, pd.concat([led, led.assign(license_nbr=["3", "4"])])) == 0
    assert changed_rows(led, led.assign(p_gbm=[.1, .25])) == 1
    assert changed_rows(led, led.iloc[:1]) == 1
    t = tie(pd.Series(["A1", "A2", "A1"]))
    assert t[0] == t[2] and 0 <= t.min() and t.max() < 1
    # the boosted model must learn an interaction the main-effects logistic cannot
    rng = np.random.default_rng(0)
    n = 6000
    df = pd.DataFrame({"license_nbr": [str(i) for i in range(n)], "industry": rng.choice(["x", "y"], n), "borough": rng.choice(["b", "q"], n),
                       "years_licensed": "under 2", "has_other_license": False, "has_valid_bbl": True})
    df["not_renewed"] = (rng.random(n) < np.where((df.industry == "x") == (df.borough == "b"), .4, .05)).astype(float)
    p = predict(fit_all(df), df)
    assert auc(p.p_gbm.to_numpy(), df.not_renewed.to_numpy()) > auc(p.p_logistic.to_numpy(), df.not_renewed.to_numpy()) + .2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", choices=["freeze", "score", "verify", "grade"])
    ap.add_argument("--db", default=str(ROOT / "survival.duckdb"))
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    threadpool_limits(1)  # OpenMP threads made a 1 s fit take minutes on a busy laptop
    self_check()
    if a.check or a.cmd is None:
        print("forecast: self-check passed")
        return
    if a.cmd == "verify":
        return verify()
    df, pulled = load_cohort(a.db)
    if a.cmd == "freeze":
        freeze(df, pulled)
    elif a.cmd == "score":
        score(df, pulled)
    else:
        write(grade(df, pulled), exploratory(df), json.loads((DIR / "manifest.json").read_text()))


if __name__ == "__main__":
    main()
