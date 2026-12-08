"""Renewal test from docs/prereg-renewal.md: does a model rank licenses that will not renew better
than the type rule? Fits on training renewals only, scores the test renewals, applies the fixed
decision rule and writes analysis/renewal.md plus a block of site/data/site.json.

    uv run python analysis/renewal.py
"""

import argparse
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[1]
SEED, BOOT, RIDGE, MIN_CELL = 7, 2000, 1e-3, 150
FEATURES = ["industry", "borough", "years_licensed", "has_other_license", "has_valid_bbl"]


def design(df: pd.DataFrame, levels: dict) -> np.ndarray:
    """One-hot with the first training level of each categorical as reference, plus intercept."""
    cols = [np.ones(len(df))]
    for f in FEATURES:
        for lv in levels[f][1:]:
            cols.append((df[f].astype(str) == lv).to_numpy(float))
    return np.column_stack(cols)


def fit_logistic(X: np.ndarray, y: np.ndarray, ridge: float = RIDGE) -> np.ndarray:
    pen = np.r_[0.0, np.full(X.shape[1] - 1, ridge)]

    def f(b):
        z = X @ b
        nll = np.sum(np.logaddexp(0, z) - y * z) + np.sum(pen * b * b)
        grad = X.T @ (1 / (1 + np.exp(-z)) - y) + 2 * pen * b
        return nll, grad

    res = minimize(f, np.zeros(X.shape[1]), jac=True, method="L-BFGS-B")
    assert res.success, res.message
    return res.x


def capture(score: np.ndarray, tiebreak: np.ndarray, y: np.ndarray, share: float) -> float:
    k = int(round(share * len(y)))
    top = np.lexsort((tiebreak, -score))[:k]
    return y[top].sum() / y.sum()


def auc(score: np.ndarray, y: np.ndarray) -> float:
    r = rankdata(score)
    n1 = y.sum()
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1))


def self_check():
    """Known answers: a logistic fit recovers its coefficients, capture and AUC on toy data."""
    rng = np.random.default_rng(0)
    x = rng.normal(size=20000)
    X = np.column_stack([np.ones_like(x), x])
    y = (rng.random(20000) < 1 / (1 + np.exp(-(-1 + 2 * x)))).astype(float)
    b = fit_logistic(X, y, ridge=0)
    assert abs(b[0] + 1) < 0.05 and abs(b[1] - 2) < 0.05, b
    yy = np.array([1, 0, 1, 0, 0, 0, 0, 0, 0, 0.0])
    assert capture(np.arange(10, 0, -1.0), np.zeros(10), yy, 0.2) == 0.5
    assert auc(np.array([3, 2, 1.0]), np.array([1, 0, 0.0])) == 1.0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", default=str(ROOT / "survival.duckdb"))
    p.add_argument("--check", action="store_true", help="self-check and fit only, write nothing")
    a = p.parse_args()
    self_check()

    con = duckdb.connect(a.db, read_only=True)
    # fixed row order, so the seeded tie-break lands on the same licenses every run
    df = con.sql("select * from main_marts.mart_renewal_cohort where split in ('train', 'test') "
                 "order by split, industry, license_nbr").df()
    unresolved = int(df.not_renewed.isna().sum())
    tr = df[df.split == "train"].dropna(subset=["not_renewed"]).reset_index(drop=True)
    te_all = df[df.split == "test"].reset_index(drop=True)

    def run(te: pd.DataFrame) -> dict:
        y_tr, y_te = tr.not_renewed.to_numpy(float), te.not_renewed.to_numpy(float)
        levels = {f: sorted(tr[f].astype(str).unique()) for f in FEATURES}
        beta = fit_logistic(design(tr, levels), y_tr)
        z = design(te, levels) @ beta
        p_model = 1 / (1 + np.exp(-z))
        ind_rate = tr.groupby("industry").not_renewed.mean()
        bor_rate = tr.groupby("borough").not_renewed.mean()
        # Rule: type rate, then borough rate, both from training; an unseen level gets the overall rate.
        rule = te.industry.map(ind_rate).fillna(y_tr.mean()).to_numpy() + \
            1e-6 * te.borough.map(bor_rate).fillna(y_tr.mean()).to_numpy()
        tie = np.random.default_rng(SEED).random(len(te))
        out = {"n_train": len(tr), "n_test": len(te), "nonrenew_train": float(y_tr.mean()),
               "nonrenew_test": float(y_te.mean()), "unresolved": unresolved}
        for s in (0.05, 0.10, 0.20):
            out[f"model_{int(s*100)}"] = capture(p_model, tie, y_te, s)
            out[f"rule_{int(s*100)}"] = capture(rule, tie, y_te, s)
        rng = np.random.default_rng(SEED)
        diffs = []
        for _ in range(BOOT):
            i = rng.integers(0, len(te), len(te))
            diffs.append(capture(p_model[i], tie[i], y_te[i], .10) - capture(rule[i], tie[i], y_te[i], .10))
        out["diff_10"] = out["model_10"] - out["rule_10"]
        out["diff_lo"], out["diff_hi"] = (float(q) for q in np.quantile(diffs, [.025, .975]))
        out["auc_model"], out["auc_rule"] = auc(p_model, y_te), auc(rule, y_te)
        out["brier_model"] = float(np.mean((p_model - y_te) ** 2))
        out["calib_gap"] = float(p_model.mean() - y_te.mean())
        slope = fit_logistic(np.column_stack([np.ones_like(z), z]), y_te, ridge=0)[1]
        out["calib_slope"] = float(slope)
        calib_ok = abs(out["calib_gap"]) <= 0.03 and 0.8 <= slope <= 1.25
        if out["diff_10"] >= 0.05 and out["diff_lo"] > 0 and calib_ok:
            out["verdict"] = "model"
        elif out["rule_10"] >= 0.20:
            out["verdict"] = "rule"
        else:
            out["verdict"] = "neither"
        out["calib_ok"] = calib_ok
        names = ["intercept"] + [f"{f}={lv}" for f in FEATURES for lv in levels[f][1:]]
        out["coef"] = dict(zip(names, (round(float(b), 3) for b in beta)))
        out["by_tenure"] = {k: float(v) for k, v in te.groupby("years_licensed").not_renewed.mean().items()}
        out["by_type"] = (df.dropna(subset=["not_renewed"]).groupby(["industry", "split"])
                          .agg(n=("not_renewed", "size"), rate=("not_renewed", "mean"),
                               due=("due_date", "first")).reset_index()
                          .assign(due=lambda d: d.due.astype(str)).to_dict("records"))
        return out

    main_res = run(te_all.dropna(subset=["not_renewed"]).reset_index(drop=True))
    alt = te_all.assign(not_renewed=te_all.not_renewed.fillna(True))
    sens = run(alt) if unresolved else main_res
    print(f"renewal: train {main_res['n_train']}, test {main_res['n_test']}, capture@10% model "
          f"{main_res['model_10']:.3f} rule {main_res['rule_10']:.3f}, verdict {main_res['verdict']}")
    if a.check:
        return
    write(main_res, sens)


def pct(x):
    return f"{x * 100:.1f}%"


def write(r: dict, sens: dict):
    verdict_text = {
        "model": "Use the model: it reaches more of the licenses that will not renew, and its "
                 "probabilities are calibrated.",
        "rule": "Use the type rule. The model does not beat it by the pre-set margin.",
        "neither": "Neither ranking passes the bars set in advance. Ranking adds little over contacting everyone due.",
    }[r["verdict"]]
    rows = sorted([t for t in r["by_type"]], key=lambda t: (t["industry"], t["split"] != "train"))
    lines = [
        "# Renewal test (docs/prereg-renewal.md)", "",
        f"Training renewals: {r['n_train']:,} ({pct(r['nonrenew_train'])} not renewed). "
        f"Test renewals: {r['n_test']:,} ({pct(r['nonrenew_test'])} not renewed). "
        f"Unresolved at the pull: {r['unresolved']}.", "",
        "| Contact the top | Model captures | Type rule captures | Random |", "|---|---|---|---|",
        *[f"| {s}% | {pct(r[f'model_{s}'])} | {pct(r[f'rule_{s}'])} | {s}% |" for s in (5, 10, 20)], "",
        f"Difference at 10%, model minus rule: {r['diff_10'] * 100:+.1f} points "
        f"(95% bootstrap interval {r['diff_lo'] * 100:+.1f} to {r['diff_hi'] * 100:+.1f}).",
        f"AUC: model {r['auc_model']:.3f}, rule {r['auc_rule']:.3f}. Brier (model): {r['brier_model']:.4f}.",
        f"Calibration on test: mean predicted minus observed {r['calib_gap'] * 100:+.1f} points, "
        f"slope {r['calib_slope']:.2f} ({'passes' if r['calib_ok'] else 'fails'}).", "",
        "Not renewed at the test renewal, by years licensed (descriptive): " + ", ".join(
            f"{k} {pct(r['by_tenure'][k])}" for k in ("under 2", "2 to 4", "4 to 8", "8 or more")) + ".", "",
        f"**Verdict: {verdict_text}**", "",
        f"Counting unresolved as not renewed: verdict {sens['verdict']}.", "",
        "## Non-renewal by type and date", "", "| Type | Split | Due | Licenses | Not renewed |",
        "|---|---|---|---|---|",
        *[f"| {t['industry']} | {t['split']} | {t['due']} | {t['n']:,} | {pct(t['rate'])} |" for t in rows], "",
        "## Model coefficients (log-odds, training fit)", "", "| Term | Coefficient |", "|---|---|",
        *[f"| {k} | {v:+.3f} |" for k, v in r["coef"].items()], "",
    ]
    (ROOT / "analysis" / "renewal.md").write_text("\n".join(lines))
    site = ROOT / "site" / "data" / "site.json"
    data = json.loads(site.read_text())
    # the site publishes no cell under 150 licenses; a type is shown only if both of its renewals clear it
    small = {t["industry"] for t in r["by_type"] if t["n"] < MIN_CELL}
    data["renewal"] = {k: v for k, v in r.items() if k not in ("coef", "by_type")} | {
        "by_type": [t for t in r["by_type"] if t["industry"] not in small], "types_total": len({t["industry"] for t in r["by_type"]})}
    site.write_text(json.dumps(data, separators=(",", ":"), default=float))
    print("wrote analysis/renewal.md and the renewal block of site/data/site.json")


if __name__ == "__main__":
    main()
