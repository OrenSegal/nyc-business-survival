"""Forecast from docs/prereg-renewal-2.md: freeze three rankers once, score each 2027 renewal at
its date minus 90 days into an append-only ledger, and grade the ledger once outcomes land.

    uv run python analysis/forecast.py freeze   # once, on the 2026-12-07 pull; refuses to refit
    uv run python analysis/forecast.py score    # every refresh: append newly due cohorts
    uv run python analysis/forecast.py verify   # every refresh: ledger still matches its published hashes
    uv run python analysis/forecast.py grade    # every refresh: forecast.md and the site block
    uv run python analysis/forecast.py --check  # self-check only (CI)
"""

import argparse
import hashlib
import io
import json
import pickle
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
LEDGER = DIR / "ledger.csv"  # kept out of git (per-license scores); its hashes are public
COMMITS = DIR / "ledger_commitments.csv"
SEED, BOOT = 7, 2000
VERDICT_ON = date(2028, 2, 1)
GRADE_LAG = timedelta(days=90)
COUNT_BAND = (0.536, 1.153)  # docs/prereg-renewal-3.md: backtest 10th and 90th percentile of actual / naive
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


def rule_score(m: dict, df: pd.DataFrame) -> np.ndarray:
    """The type's rate, with the borough's rate small enough to only order licenses within a type."""
    return (df.industry.map(m["ind_rate"]).fillna(m["overall"]).to_numpy()
            + 1e-6 * df.borough.map(m["bor_rate"]).fillna(m["overall"]).to_numpy())


def predict(m: dict, df: pd.DataFrame) -> pd.DataFrame:
    z = design(df, m["levels"]) @ np.array(m["beta"])
    return pd.DataFrame({"p_logistic": 1 / (1 + np.exp(-z)),
                         "p_gbm": m["gbm"].predict_proba(as_cat(df, m["levels"]))[:, 1],
                         "rule_score": rule_score(m, df), "tie": tie(df.license_nbr)}, index=df.index)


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
    if COMMITS.exists() and not LEDGER.exists():
        sys.exit("score: the ledger is not here (it is kept out of git); score where it lives")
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
    commit(pulled)
    print(f"score: appended {len(new):,} licenses due "
          + ", ".join(sorted({str(d) for d in new.due_date})))


def read_ledger(text: str | None = None) -> pd.DataFrame:
    if text is None and not LEDGER.exists():
        return pd.DataFrame(columns=LEDGER_COLS)
    led = pd.read_csv(io.StringIO(text) if text is not None else LEDGER, dtype={"license_nbr": str})
    for c in ("due_date", "features_as_of", "scored_on"):
        led[c] = pd.to_datetime(led[c]).dt.date
    return led


def prefix_hash(lines: list[str], rows: int) -> str:
    """SHA-256 of the header and the first `rows` lines of the ledger, exactly as written."""
    return hashlib.sha256("".join(lines[:rows + 1]).encode()).hexdigest()


def commit(pulled: date):
    lines = LEDGER.read_text().splitlines(keepends=True)
    old = COMMITS.read_text() if COMMITS.exists() else "scored_on,rows,sha256\n"
    COMMITS.write_text(old + f"{pulled},{len(lines) - 1},{prefix_hash(lines, len(lines) - 1)}\n")


def bad_commitments(lines: list[str], commits: pd.DataFrame) -> list[str]:
    return [f"{r.scored_on} ({r.rows} rows)" for r in commits.itertuples()
            if r.rows > len(lines) - 1 or prefix_hash(lines, r.rows) != r.sha256]


def verify():
    if not LEDGER.exists():
        print("verify: the ledger is not here (it is kept out of git); skipped")
        return
    bad = bad_commitments(LEDGER.read_text().splitlines(keepends=True), pd.read_csv(COMMITS))
    assert not bad, f"ledger no longer matches its published hashes at: {', '.join(bad)}; it is append-only"
    print("verify: the ledger matches every published hash")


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


def counts(rows: pd.DataFrame, rates: dict) -> pd.DataFrame:
    """Addendum 3: per due date, naive (type rate x licenses) and model (sum of probabilities) counts."""
    c = rows.assign(naive=rows.industry.map(rates)).groupby(["industry", "due_date"]).agg(
        n=("license_nbr", "size"), naive=("naive", "sum"), model=("p_logistic", "sum"),
        **({"actual": ("not_renewed", "sum")} if "not_renewed" in rows else {})).reset_index()
    return c.assign(lo=c.naive * COUNT_BAND[0], hi=c.naive * COUNT_BAND[1])


def count_verdict(c: pd.DataFrame) -> dict:
    werr = {k: float((c[k] - c.actual).abs().sum() / c.actual.sum()) for k in ("naive", "model")}
    pick = "model" if werr["model"] <= werr["naive"] - 0.01 else "naive"
    return {"wape_naive": werr["naive"], "wape_model": werr["model"], "forecaster": pick,
            "good_enough": werr[pick] <= 0.15, "inside_80": int(((c.actual >= c.lo) & (c.actual <= c.hi)).sum()),
            "dates": len(c)}


def without_largest(c: pd.DataFrame) -> dict:
    """The count error again without the type with the most licenses, which can carry the pooled figure."""
    big = c.n.idxmax()
    rest = count_verdict(c.drop(big))
    return {"largest": c.industry[big], "largest_share": float(c.n[big] / c.n.sum()),
            "wape_naive_rest": rest["wape_naive"], "wape_model_rest": rest["wape_model"]}


def verdicts(g: pd.DataFrame, unresolved: pd.DataFrame) -> dict:
    """Both pre-registered verdicts, and the same with unresolved rows counted as not renewed."""
    main_ = evaluate(g)
    sens = evaluate(pd.concat([g, unresolved.assign(not_renewed=1.0)])) if len(unresolved) else main_
    return {"main": main_, "unresolved_as_lapsed": {k: sens[k] for k in ("verdict_a", "verdict_b")}}


def grade(df: pd.DataFrame, led: pd.DataFrame, pulled: date, verdict_file: Path = DIR / "verdict.json",
          m: dict | None = None) -> dict:
    if m is None:
        m = json.loads((DIR / "logistic_rule.json").read_text())
    fc = df[df.split == "forecast"][["license_nbr", "industry", "borough", "due_date", "not_renewed"]]
    sched = (fc.groupby(["industry", "due_date"]).size().rename("cohort").reset_index().sort_values("due_date"))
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
    graded = {(x["industry"], x["due"]) for x in rows if x["status"] == "graded"}
    in_graded = lambda d: [(i, str(x)) in graded for i, x in zip(d.industry, d.due_date)]
    g = led[in_graded(led)].merge(fc.drop(columns="industry"), on=["license_nbr", "due_date"],
                                  how="left", indicator=True)
    fc_g = fc[in_graded(fc)]
    out = {"pulled": str(pulled), "verdict_on": str(VERDICT_ON), "schedule": rows,
           "dropped_gone": int((g._merge == "left_only").sum()),
           "missing_from_ledger": int(len(fc_g) - fc_g.merge(led[["license_nbr", "due_date"]]).shape[0]),
           "unresolved": int(((g._merge == "both") & g.not_renewed.isna()).sum()), "per_date": []}
    g = g[g._merge == "both"]
    # the ledger's six decimals drop the rule's borough tie-break, and its rows never change: rebuild it here
    g = g.assign(rule_score=rule_score(m, g))
    unres, g = g[g.not_renewed.isna()], g.dropna(subset=["not_renewed"])
    for (i, d), part in g.groupby(["industry", "due_date"]):
        if part.not_renewed.nunique() == 2:
            out["per_date"].append({"industry": i, "due": str(d)} | evaluate(part, boot=False))
    if len(g) and g.not_renewed.nunique() == 2:
        out["interim"] = evaluate(g, boot=False)
    # count forecasts for every scored date; actuals only where graded
    out["counts"] = counts(led, m["ind_rate"]).assign(due_date=lambda d: d.due_date.astype(str)).to_dict("records")
    cg = counts(g, m["ind_rate"]) if len(g) else pd.DataFrame()
    out["counts_graded"] = cg.assign(due_date=lambda d: d.due_date.astype(str)).to_dict("records") if len(cg) else []
    out["final"] = pulled >= VERDICT_ON
    if out["final"]:
        # fixed once, at the first refresh on or after VERDICT_ON; later refreshes read it back
        if not verdict_file.exists():
            verdict_file.write_text(json.dumps({"graded_on_pull": str(pulled)} | verdicts(g, unres)
                                               | {"counts": count_verdict(cg)}, indent=1, default=float))
        out["verdict"] = json.loads(verdict_file.read_text())
    return out


def exploratory(df: pd.DataFrame) -> dict:
    """Post hoc: the challenger on the spent addendum 1 split. Decides nothing."""
    tr = df[df.split == "train"].dropna(subset=["not_renewed"]).reset_index(drop=True)
    te = df[df.split == "test"].dropna(subset=["not_renewed"]).reset_index(drop=True)
    m = fit_all(tr)
    p = predict(m, te)
    c = counts(pd.concat([te[["license_nbr", "industry", "due_date", "not_renewed"]], p], axis=1), m["ind_rate"])
    return (evaluate(pd.concat([te[["not_renewed"]], p], axis=1), boot=False)
            | {"n_train": len(tr), "count_backtest": count_verdict(c) | without_largest(c)})


def pct(x):
    return f"{x * 100:.1f}%"


def report(res: dict, exp: dict, man: dict) -> tuple[str, dict]:
    sch = res["schedule"]
    n_scored = sum(x["scored"] or 0 for x in sch)
    lines = [
        "# 2027 renewal forecast (docs/prereg-renewal-2.md)", "",
        f"Three rankers were refit on {man['training_rows']:,} resolved 2025-26 renewals "
        f"({pct(man['training_nonrenewal'])} not renewed) and frozen on the {man['frozen_on_pull']} pull: "
        "the type rule and the logistic model, by the same methods as addendum 1, and a gradient-boosted "
        "challenger. Their file hashes are in `forecast/manifest.json`; the refresh checks them before every use.", "",
        f"Latest pull: {res['pulled']}. Licenses scored so far: {n_scored:,}. "
        f"The verdicts are fixed at the first refresh on or after {res['verdict_on']}.", "",
        "| Type | Due | Cohort now | Scored | Scored on | Scored from | Graded from | Status |",
        "|---|---|---|---|---|---|---|---|",
        *[f"| {x['industry']} | {x['due']} | {x['cohort']:,} | {x['scored'] or '-'} | {x['scored_on'] or '-'} "
          f"| {x['score_from']} | {x['grade_from']} | {x['status']} |" for x in sch], "",
        f"At graded dates: {res['dropped_gone']} ledger rows no longer in the cohort, "
        f"{res['missing_from_ledger']} cohort rows not in the ledger, {res['unresolved']} unresolved; "
        "all left out of grading.", "",
    ]
    tab = lambda r: ["| Contact the top | Rule | Logistic | Boosted |", "|---|---|---|---|",
                     *[f"| {s}% | {pct(r[f'rule_{s}'])} | {pct(r[f'logistic_{s}'])} | {pct(r[f'gbm_{s}'])} |"
                       for s in (5, 10, 20)], ""]
    if "verdict" in res:
        v, r = res["verdict"], res["verdict"]["main"]
        lines += [f"## Result, fixed on the {v['graded_on_pull']} pull: {r['n']:,} renewals, "
                  f"{pct(r['nonrenew'])} not renewed", "", *tab(r),
                  f"Logistic minus rule at 10%: 95% interval {r['a_lo'] * 100:+.1f} to {r['a_hi'] * 100:+.1f} points. "
                  f"Boosted minus logistic: {r['b_lo'] * 100:+.1f} to {r['b_hi'] * 100:+.1f}. "
                  f"Calibration slope: logistic {r['slope_logistic']:.2f}, boosted {r['slope_gbm']:.2f}.", "",
                  f"**Verdict A: {r['verdict_a']}. Verdict B: {r['verdict_b']}.** With unresolved rows counted "
                  f"as not renewed: A {v['unresolved_as_lapsed']['verdict_a']}, B {v['unresolved_as_lapsed']['verdict_b']}.", ""]
    elif "interim" in res:
        r = res["interim"]
        lines += [f"## Interim, descriptive: {r['n']:,} graded renewals, {pct(r['nonrenew'])} not renewed", "", *tab(r)]
    else:
        lines += ["No due date has reached its grading date, so there is no forecast result yet.", ""]
    if res["counts"]:
        cg = {(c["industry"], c["due_date"]): c for c in res["counts_graded"]}
        lines += ["## How many will lapse (addendum 3)", "",
                  "Naive: the type's 2025-26 rate times licenses scored. Model: the sum of frozen logistic "
                  "probabilities. The 80% interval comes from how far types moved between the last two renewals.", "",
                  "| Type | Due | Licenses | Naive | 80% interval | Model | Actual |", "|---|---|---|---|---|---|---|",
                  *[f"| {c['industry']} | {c['due_date']} | {c['n']:,} | {c['naive']:,.0f} | {c['lo']:,.0f} to {c['hi']:,.0f} "
                    f"| {c['model']:,.0f} | {cg[(c['industry'], c['due_date'])]['actual']:,.0f} |"
                    if (c['industry'], c['due_date']) in cg else
                    f"| {c['industry']} | {c['due_date']} | {c['n']:,} | {c['naive']:,.0f} | {c['lo']:,.0f} to {c['hi']:,.0f} "
                    f"| {c['model']:,.0f} | not yet |" for c in res["counts"]], ""]
        if "verdict" in res and "counts" in res["verdict"]:
            cv = res["verdict"]["counts"]
            lines += [f"**Plan with: {cv['forecaster']}** (weighted error naive {pct(cv['wape_naive'])}, model "
                      f"{pct(cv['wape_model'])}; {'good enough' if cv['good_enough'] else 'not good enough'} by the 15% bar). "
                      f"{cv['inside_80']} of {cv['dates']} dates inside their 80% interval.", ""]
    if res["per_date"]:
        lines += ["### By due date, descriptive", "", "| Type | Due | Renewals | Rule @10% | Logistic @10% | Boosted @10% |",
                  "|---|---|---|---|---|---|",
                  *[f"| {d['industry']} | {d['due']} | {d['n']:,} | {pct(d['rule_10'])} | {pct(d['logistic_10'])} "
                    f"| {pct(d['gbm_10'])} |" for d in res["per_date"]], ""]
    lines += [
        "## Exploratory, post hoc: the challenger on the spent addendum 1 split", "",
        f"Fit on {exp['n_train']:,} 2023-24 renewals, scored on {exp['n']:,} 2025-26 renewals that "
        "were already seen. This decides nothing; it is here so the challenger is not a black box. "
        "Ties are broken by a hash of the license number here, so the logistic figures can differ from "
        "addendum 1's by a tenth of a point.", "", *tab(exp),
        f"AUC: rule {exp['auc_rule']:.3f}, logistic {exp['auc_logistic']:.3f}, boosted {exp['auc_gbm']:.3f}. "
        f"Brier: logistic {exp['brier_logistic']:.4f}, boosted {exp['brier_gbm']:.4f}. Calibration slope: "
        f"logistic {exp['slope_logistic']:.2f}, boosted {exp['slope_gbm']:.2f}.", "",
        f"Counts, same split: weighted error {pct(exp['count_backtest']['wape_naive'])} for the naive type rate, "
        f"{pct(exp['count_backtest']['wape_model'])} for the logistic model. Without {exp['count_backtest']['largest']}, "
        f"{pct(exp['count_backtest']['largest_share'])} of the licenses: {pct(exp['count_backtest']['wape_naive_rest'])} "
        f"and {pct(exp['count_backtest']['wape_model_rest'])}. One backtest, one renewal step.", "",
    ]
    keep = ("rule_10", "logistic_10", "gbm_10", "n", "nonrenew", "verdict_a", "verdict_b")
    best = res["verdict"]["main"] if "verdict" in res else res.get("interim", {})
    block = {"pulled": res["pulled"], "verdict_on": res["verdict_on"],
             "frozen_on": man["frozen_on_pull"], "training_rows": man["training_rows"],
             "schedule": [x | {"last_rate": man.get("ind_rate", {}).get(x["industry"])} for x in sch if x["cohort"] >= 150],
             "types_total": len(sch), "scored": n_scored,
             "result": {k: v for k, v in best.items() if k in keep} or None,
             "final": "verdict" in res,
             "exploratory": {k: exp[k] for k in ("rule_10", "logistic_10", "gbm_10", "auc_rule", "auc_logistic", "auc_gbm",
                                                 "count_backtest")},
             "counts": [c for c in res["counts"] if c["n"] >= 150],
             "counts_graded": [c for c in res["counts_graded"] if c["n"] >= 150],
             "count_verdict": res.get("verdict", {}).get("counts")}
    return "\n".join(lines), block


def write(res: dict, exp: dict, man: dict):
    text, block = report(res, exp, man)
    (ROOT / "analysis" / "forecast.md").write_text(text)
    site = ROOT / "site" / "data" / "site.json"
    data = json.loads(site.read_text())
    data["forecast"] = block
    site.write_text(json.dumps(data, separators=(",", ":"), default=float))
    # planner export (docs/product.md): one row per 2027 date, counts only once a date is scored
    rates = json.loads((DIR / "logistic_rule.json").read_text())["ind_rate"]
    cnt = {(c["industry"], c["due_date"]): c for c in res["counts"]}
    act = {(c["industry"], c["due_date"]): c["actual"] for c in res["counts_graded"]}
    out = ROOT / "exports" / "planner"
    out.mkdir(parents=True, exist_ok=True)
    cal = pd.DataFrame([{
        "license_type": x["industry"], "due_date": x["due"], "licenses_due": x["cohort"],
        "last_lapse_rate": round(rates.get(x["industry"], float("nan")), 4), "scored_on": x["scored_on"],
        "forecast_lapses": round(cnt[k]["naive"]) if (k := (x["industry"], x["due"])) in cnt else None,
        "low_80": round(cnt[k]["lo"]) if k in cnt else None, "high_80": round(cnt[k]["hi"]) if k in cnt else None,
        "model_lapses": round(cnt[k]["model"]) if k in cnt else None, "actual_lapses": act.get(k),
        "status": x["status"]} for x in res["schedule"] if x["cohort"] >= 150
    ]).astype({c: "Int64" for c in ("forecast_lapses", "low_80", "high_80", "model_lapses", "actual_lapses")})
    cal.to_csv(out / "renewal_calendar_2027.csv", index=False)
    cal.to_csv(ROOT / "site" / "data" / "renewal_calendar_2027.csv", index=False)  # the site's download link
    print("wrote analysis/forecast.md, the forecast block of site/data/site.json and exports/planner/")


GOLDEN = DIR / "golden.csv"


def golden_rows() -> pd.DataFrame:
    """Fixed feature rows spanning every level, no license data, for a load-and-reproduce check."""
    m = json.loads((DIR / "logistic_rule.json").read_text())
    lv = m["levels"]
    n = max(len(v) for v in lv.values())
    return pd.DataFrame({f: [lv[f][i % len(lv[f])] for i in range(n)] for f in FEATURES} | {"license_nbr": [f"G{i}" for i in range(n)]})


def check_golden():
    if not GOLDEN.exists():
        return
    want = pd.read_csv(GOLDEN, dtype=str)
    got = predict(load_model(), want[FEATURES + ["license_nbr"]])
    for c in ("p_logistic", "p_gbm", "rule_score"):
        assert np.allclose(got[c].to_numpy(), want[c].astype(float).to_numpy(), atol=1e-9), c


def self_check():
    led = pd.DataFrame({"license_nbr": ["1", "2"], "industry": ["a", "a"], "due_date": [date(2027, 1, 1)] * 2,
                        "features_as_of": [date(2026, 10, 3)] * 2, "scored_on": [date(2026, 12, 7)] * 2,
                        "p_logistic": [.1, .2], "p_gbm": [.1, .2], "rule_score": [.3, .3], "tie": [.5, .6]})
    lines = ["h\n", "a\n", "b\n"]
    cm = pd.DataFrame({"scored_on": ["x"], "rows": [1], "sha256": [prefix_hash(lines, 1)]})
    assert not bad_commitments(lines + ["c\n"], cm) and bad_commitments(["h\n", "A\n", "b\n"], cm)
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
    # grading end to end on a synthetic resolved cohort past the verdict date: both verdicts are
    # written once and read back unchanged on a later pull
    import tempfile
    # cells chosen so the main-effects logistic ranks the wrong cell first and trees do not
    rate = {("x", "b"): .05, ("x", "q"): .5, ("y", "b"): .5, ("y", "q"): .2}
    df["not_renewed"] = (rng.random(n) < np.array([rate[k] for k in zip(df.industry, df.borough)])).astype(float)
    m = fit_all(df)
    p = predict(m, df)
    due = date(2027, 2, 28)
    fc = df.assign(split="forecast", due_date=due, features_as_of=due - timedelta(days=90))
    fc.loc[:9, "not_renewed"] = np.nan
    sl = pd.concat([fc[["license_nbr", "industry", "due_date", "features_as_of"]].assign(scored_on=date(2026, 12, 7)),
                    p.assign(rule_score=p.rule_score.round(6))], axis=1).iloc[5:]  # as the ledger stores it
    with tempfile.TemporaryDirectory() as tmp:
        vf = Path(tmp) / "verdict.json"
        r1 = grade(fc, sl, date(2028, 2, 5), vf, m)
        y = fc.not_renewed.to_numpy()[10:]
        exact, stored = (capture(s.to_numpy()[10:], p.tie.to_numpy()[10:], y, .10)
                         for s in (p.rule_score, p.rule_score.round(6)))
        assert exact != stored and r1["verdict"]["main"]["rule_10"] == exact, "the rule lost its borough tie-break"
        assert r1["verdict"]["counts"]["dates"] == 2 and "forecaster" in r1["verdict"]["counts"]
        assert r1["unresolved"] == 5 and r1["missing_from_ledger"] == 5 and r1["dropped_gone"] == 0
        assert r1["verdict"]["main"]["verdict_b"] == "switch", r1["verdict"]["main"]
        text, block = report(r1, r1["interim"] | {"n_train": 1, "count_backtest": r1["verdict"]["counts"] | without_largest(pd.DataFrame(r1["counts_graded"]))}, {"frozen_on_pull": "x", "training_rows": 1,
                                                                    "training_nonrenewal": .2})
        assert "Verdict A:" in text and block["final"] and block["result"]["verdict_b"] == "switch"
        vf.write_text(vf.read_text().replace('"switch"', '"keep"'))
        assert grade(fc, sl, date(2028, 3, 1), vf, m)["verdict"]["main"]["verdict_b"] == "keep"
        assert "verdict" not in grade(fc, sl, date(2027, 6, 1), vf, m)
    c = count_verdict(pd.DataFrame({"actual": [100., 50], "naive": [90., 50], "model": [100., 50], "lo": [80., 40], "hi": [99., 60]}))
    assert abs(c["wape_naive"] - 10 / 150) < 1e-12 and c["forecaster"] == "model" and c["inside_80"] == 1
    # a large type forecast exactly hides a small one that is 20% off
    c = without_largest(pd.DataFrame({"industry": ["small", "big"], "n": [100, 900], "actual": [50., 200], "naive": [40., 200],
                                      "model": [50., 200], "lo": [0., 0], "hi": [99., 999]}))
    assert c["largest"] == "big" and c["largest_share"] == .9 and abs(c["wape_naive_rest"] - .2) < 1e-12 and c["wape_model_rest"] == 0
    check_golden()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", choices=["freeze", "score", "verify", "grade", "golden"])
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
    if a.cmd == "golden":
        assert not GOLDEN.exists(), "golden rows already written"
        g = golden_rows()
        pd.concat([g, predict(load_model(), g)], axis=1).to_csv(GOLDEN, index=False, float_format="%.12f")
        return print(f"wrote {len(g)} golden rows")
    df, pulled = load_cohort(a.db)
    if a.cmd == "freeze":
        freeze(df, pulled)
    elif a.cmd == "score":
        score(df, pulled)
    else:
        man = json.loads((DIR / "manifest.json").read_text())
        man["ind_rate"] = json.loads((DIR / "logistic_rule.json").read_text())["ind_rate"]
        write(grade(df, read_ledger(), pulled), exploratory(df), man)


if __name__ == "__main__":
    main()
