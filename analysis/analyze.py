"""Read the marts, cross-check the SQL survival curves with lifelines, run the pre-registered
checks and the complaints test, and write analysis/results.md.

    uv run python analysis/analyze.py            # full run, writes results.md and the chart
    uv run python analysis/analyze.py --check    # CI: cross-check only, writes nothing
"""

import argparse
import math
from pathlib import Path

import duckdb
import pandas as pd
from lifelines import KaplanMeierFitter

ROOT = Path(__file__).resolve().parent.parent
HORIZONS = [12, 36, 60]
DAYS = {m: round(m * 30.4375) for m in HORIZONS}
TRUNCATION = pd.Timestamp("2022-12-30")  # same as dbt var truncation_date
Z = 1.959964


def km_at(df: pd.DataFrame, entry="entry_day", exit="exit_day", event="is_event"):
    """lifelines KM with delayed entry; survival and log-log CI at each horizon."""
    kmf = KaplanMeierFitter().fit(df[exit], df[event].astype(bool), entry=df[entry])
    out = {}
    for m, d in DAYS.items():
        s = float(kmf.survival_function_at_times(d).iloc[0])
        ci = kmf.confidence_interval_
        row = ci[ci.index <= d].iloc[-1] if (ci.index <= d).any() else None
        out[m] = (s, None if row is None else float(row.iloc[0]), None if row is None else float(row.iloc[1]))
    return out


def cross_check(con, spells: pd.DataFrame) -> list[str]:
    """SQL Kaplan-Meier must match lifelines to 0.001 at every horizon (pre-registered)."""
    summary = con.sql("select * from main_marts.mart_survival_summary").df()
    groups = [("all", "Premises", spells[spells.license_type == "Premises"]),
              ("all", "Individual", spells[spells.license_type == "Individual"])]
    prem = spells[(spells.license_type == "Premises") & spells.has_valid_borough]
    groups += [("borough", b, g) for b, g in prem.groupby("borough")]
    big = summary[summary.group_type == "industry"].group_name.unique()
    groups += [("industry", i, g) for i, g in spells[spells.license_type == "Premises"].groupby("industry") if i in big]
    lines, worst = [], 0.0
    for gt, gn, g in groups:
        py = km_at(g)
        for m in HORIZONS:
            sql = summary[(summary.group_type == gt) & (summary.group_name == gn) & (summary.months == m)].iloc[0]
            if pd.isna(sql.survival):  # horizon outside the group's follow-up
                continue
            worst = max(worst, abs(sql.survival - py[m][0]))
            if py[m][1] is not None and not pd.isna(sql.ci_low):
                worst = max(worst, abs(sql.ci_low - py[m][1]), abs(sql.ci_high - py[m][2]))
    lines.append(f"SQL against lifelines: {len(groups)} groups x {len(HORIZONS)} horizons, "
                 f"largest difference in survival or interval bounds {worst:.2e}.")
    assert worst < 1e-3, f"SQL Kaplan-Meier differs from lifelines by {worst}"
    return lines


def mantel_haenszel(df: pd.DataFrame, exposure: str, outcome="ended_in_window", strata="stratum"):
    """Mantel-Haenszel risk ratio with the Greenland-Robins 95% interval."""
    num = den = var_num = 0.0
    for _, g in df.groupby(strata):
        e, u = g[g[exposure]], g[~g[exposure]]
        n1, n0 = len(e), len(u)
        if n1 == 0 or n0 == 0:
            continue
        a, c, n = e[outcome].sum(), u[outcome].sum(), n1 + n0
        num += a * n0 / n
        den += c * n1 / n
        var_num += (n1 * n0 * (a + c) - a * c * n) / n**2
    rr = num / den
    se = math.sqrt(var_num / (num * den))
    return rr, rr * math.exp(-Z * se), rr * math.exp(Z * se)


def pct(x):
    return "n/a" if x is None or pd.isna(x) else f"{100 * x:.1f}%"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    p.add_argument("--db", default=str(ROOT / "survival.duckdb"))
    a = p.parse_args()

    con = duckdb.connect(a.db, read_only=True)
    spells = con.sql("""
        select f.*, i.industry, l.borough, b.business_unique_id
        from main_marts.fct_license_spells f
        join main_marts.dim_industry i using (industry_key)
        join main_marts.dim_location l using (location_key)
        join main_marts.dim_business b using (business_key)
    """).df()
    check_lines = cross_check(con, spells)
    print("\n".join(check_lines))
    if a.check:
        return

    out = ["# Results", "", "Written by `uv run python analysis/analyze.py` from the DuckDB build. "
           "Do not edit by hand.", ""]
    pulled = con.sql("select max(pulled_on) from main_intermediate.int_license_spells").fetchall()[0][0]
    out += [f"License data pulled {pulled}. 311 exposure window 2023.", ""]

    # Data quality
    qa = con.sql("select source, rule, action, rows_caught from main_quarantine.qa_summary order by source, action, rows_caught desc").df()
    staged = con.sql("select count(*) from main_staging.stg_dcwp__licenses").fetchall()[0][0]
    out += ["## Data quality", "", f"License rows staged: {staged:,}. Spells kept: {len(spells):,}.", "",
            "| Source | Rule | Action | Rows |", "|---|---|---|---|"]
    out += [f"| {r.source} | {r.rule} | {r.action} | {r.rows_caught:,} |" for r in qa.itertuples()]

    # Part 1
    summ = con.sql("select * from main_marts.mart_survival_summary").df()
    def row(gt, gn, m):
        return summ[(summ.group_type == gt) & (summ.group_name == gn) & (summ.months == m)].iloc[0]
    n_by = {("all", "Premises"): (spells.license_type == "Premises").sum(),
            ("all", "Individual"): (spells.license_type == "Individual").sum()}
    prem = spells[spells.license_type == "Premises"]
    for b, g in prem[prem.has_valid_borough].groupby("borough"):
        n_by[("borough", b)] = len(g)
    for i, g in prem.groupby("industry"):
        n_by[("industry", i)] = len(g)

    def table(gt, names):
        lines = ["| Group | Licenses | 12 months | 36 months (95% CI) | 60 months | High loss |", "|---|---|---|---|---|---|"]
        for gn in names:
            r12, r36, r60 = row(gt, gn, 12), row(gt, gn, 36), row(gt, gn, 60)
            flag = "yes" if not pd.isna(r36.is_high_loss) and r36.is_high_loss else ""
            lines.append(f"| {gn} | {n_by[(gt, gn)]:,} | {pct(r12.survival)} | {pct(r36.survival)} "
                         f"({pct(r36.ci_low)} to {pct(r36.ci_high)}) | {pct(r60.survival)} | {flag} |")
        return lines

    bench = row("all", "Premises", 36)
    out += ["", "## Part 1: survival by industry and borough", "",
            "Kaplan-Meier with delayed entry. 'High loss' means the upper end of the 36-month interval "
            f"is below the all-Premises figure ({pct(bench.survival)}).", ""]
    out += table("all", ["Premises", "Individual"]) + [""]
    boroughs = summ[(summ.group_type == "borough") & (summ.months == 36)].sort_values(["survival", "group_name"], na_position="last").group_name
    out += table("borough", list(boroughs)) + [""]
    inds = summ[(summ.group_type == "industry") & (summ.months == 36)].sort_values(["survival", "group_name"], na_position="last").group_name
    out += table("industry", list(inds)) + [""]

    yrs = summ[(summ.group_type == "issue_year") & (summ.months == 12)].sort_values("group_name")
    out += ["Issue-year cohorts, 12-month survival. Cohorts issued before 2023 are conditional on lasting "
            "into 2023, so they are not comparable with later ones:", "",
            "| Issued | 12 months |", "|---|---|"]
    out += [f"| {r.group_name} | {pct(r.survival)} |" for r in yrs.itertuples() if r.group_name >= "2015"]
    out += ["", "n/a: no license in that cohort was at risk at 12 months. Licenses issued before 2023 only "
            "enter the data when they reach 2023, by which time they are past their first year."]

    # What a naive analysis would have said
    naive = prem.copy()
    naive["entry0"] = 0
    naive_36 = km_at(naive, entry="entry0")[36][0]
    out += ["", f"Ignoring the deleted history (entry at day 0 for everyone) gives 36-month survival of "
            f"{pct(naive_36)} for Premises licenses, against {pct(bench.survival)} with delayed entry.", ""]

    # Pre-registered checks
    out += ["## Checks fixed in advance", ""]
    out += [f"- {line}" for line in check_lines]
    # 1. business level: a business ends when its last license ends
    biz = prem.groupby("business_unique_id").agg(issue=("issue_date", "min"), end=("end_date", "max"),
                                                  ended=("is_event", "all")).reset_index()
    biz["entry"] = (biz.issue.where(biz.issue > TRUNCATION, TRUNCATION) - biz.issue).dt.days
    biz["exit"] = (biz.end - biz.issue).dt.days
    biz = biz[biz.exit > biz.entry]
    b36 = km_at(biz, entry="entry", exit="exit", event="ended")[36]
    out.append(f"- Business level (Premises, {len(biz):,} businesses): 36-month survival {pct(b36[0])} "
               f"({pct(b36[1])} to {pct(b36[2])}), against {pct(bench.survival)} at license level.")
    # 2. drop rows whose end date is the pull date because the real one is unknown
    clean = prem[~prem.end_date_imputed]
    c36 = km_at(clean)[36]
    out.append(f"- Without the {prem.end_date_imputed.sum():,} ended Premises licenses that have no real end date: "
               f"36-month survival {pct(c36[0])} ({pct(c36[1])} to {pct(c36[2])}).")
    for b, g in clean[clean.has_valid_borough].groupby("borough"):
        out.append(f"  - {b}: {pct(km_at(g)[36][0])} (primary {pct(row('borough', b, 36).survival)})")

    # Deviation: the pre-registered event definition counted category conversions as closures.
    conv = prem.is_category_conversion
    as_registered = prem.assign(is_event=prem.is_event | conv)
    # Check the real expiration, not end_date (which the conversion flag resets to the pull date).
    early = con.sql("""select count(*) from main_quarantine.qa_license_issues q
                       join main_staging.stg_dcwp__licenses s using (license_nbr)
                       where q.rule = 'closed_by_category_conversion' and s.expiration_date < date '2026-01-01'""").fetchall()[0][0]
    assert early == 0, f"{early} conversions expire inside the Part 2 window"
    reg_all = km_at(as_registered)[36]
    elec = prem.industry == "Electronics"
    reg_elec = km_at(as_registered[elec])[36]
    out += ["", "## Deviation from the plan", "",
            f"After the plan was committed I found {int(conv.sum()):,} Premises licenses with status Close whose "
            "business holds a newer running license in the merged category. DCWP closed the old license number "
            "when it merged the electronics categories in September 2026. These are renumberings, so the build "
            "treats them as still running (rule `closed_by_category_conversion`). Under the definition as "
            "registered, which counts them as closures:", "",
            f"- All Premises, 36 months: {pct(reg_all[0])} as registered, {pct(row('all', 'Premises', 36).survival)} corrected.",
            f"- Electronics, 36 months: {pct(reg_elec[0])} as registered, {pct(row('industry', 'Electronics', 36).survival)} corrected.",
            ""]
    # Which high-loss flags depend on the correction
    flips = []
    for gt, col, pool in (("industry", "industry", prem), ("borough", "borough", prem[prem.has_valid_borough])):
        for gn, g in as_registered.loc[pool.index].groupby(col):
            if not ((summ.group_type == gt) & (summ.group_name == gn)).any():
                continue
            r = row(gt, gn, 36)
            if pd.isna(r.survival):
                continue
            hi_reg = km_at(g)[36][2]
            reg_flag = hi_reg is not None and hi_reg < reg_all[0]
            if reg_flag != bool(r.is_high_loss):
                flips.append(f"{gn} ({'flagged only after' if r.is_high_loss else 'flagged only before'} the correction)")
    out += ["High-loss flags that change with the correction: " + (", ".join(flips) if flips else "none") + ".",
            "", "Part 2 is unaffected: every conversion falls after its outcome window closes."]

    # Part 2
    lm = con.sql("select * from main_marts.mart_complaint_landmark").df()
    rr, lo, hi = mantel_haenszel(lm, "is_exposed")
    prr, plo, phi = mantel_haenszel(lm, "is_placebo_exposed")
    exp_risk = lm[lm.is_exposed].ended_in_window.mean()
    unexp_risk = lm[~lm.is_exposed].ended_in_window.mean()
    c1, c2, c3 = rr >= 1.25, lo > 1.0, (prr - 1) < 0.5 * (rr - 1)
    if not c2:
        verdict = "No evidence that business complaints predict closure. Do not use them to target outreach."
    elif not c3:
        verdict = "Complaints predict closure, but the placebo does nearly as well: cannot separate the business from its building or block."
    elif not c1:
        verdict = "A real but small difference. Not worth targeting outreach on."
    else:
        verdict = "Business complaints pass all three conditions. Use them as an outreach signal."
    out += ["", "## Part 2: do complaints predict closure", "",
            f"Landmark cohort: {len(lm):,} Premises licenses running on 2024-01-01 with a valid parcel; "
            f"{lm.is_exposed.sum():,} had at least one business complaint at their parcel in 2023, "
            f"{lm.is_placebo_exposed.sum():,} at least one HEAT/HOT WATER complaint.", "",
            f"Crude two-year closure risk: {pct(exp_risk)} with complaints, {pct(unexp_risk)} without.", "",
            "| Exposure | Mantel-Haenszel risk ratio | 95% CI |", "|---|---|---|",
            f"| Business complaint at the parcel in 2023 | {rr:.2f} | {lo:.2f} to {hi:.2f} |",
            f"| Placebo: HEAT/HOT WATER at the parcel in 2023 | {prr:.2f} | {plo:.2f} to {phi:.2f} |", "",
            f"Decision rule: risk ratio at least 1.25 ({'met' if c1 else 'not met'}), lower bound above 1.0 "
            f"({'met' if c2 else 'not met'}), placebo excess under half the main excess ({'met' if c3 else 'not met'}).", "",
            f"**Verdict: {verdict}**", "",
            "Dose (crude, not tested):", "", "| Business complaints in 2023 | Licenses | Ended within two years |", "|---|---|---|"]
    lm["dose"] = pd.cut(lm.n_business_complaints, [-1, 0, 2, 10**9], labels=["0", "1-2", "3 or more"])
    for d, g in lm.groupby("dose", observed=True):
        out.append(f"| {d} | {len(g):,} | {pct(g.ended_in_window.mean())} |")
    # Same test without the imputed end dates
    rr2, lo2, hi2 = mantel_haenszel(lm[~lm.end_date_imputed], "is_exposed")
    out += ["", f"Without licenses that have no real end date: risk ratio {rr2:.2f} ({lo2:.2f} to {hi2:.2f})."]

    (ROOT / "analysis" / "results.md").write_text("\n".join(out) + "\n")
    chart(con, ROOT / "charts" / "survival_by_borough.png")
    print("wrote analysis/results.md and charts/survival_by_borough.png")


def chart(con, path: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    curve = con.sql("""select group_name, day, survival from main_marts.mart_survival_curve
                       where group_type in ('borough') or (group_type = 'all' and group_name = 'Premises')
                       order by group_name, day""").df()
    colors = {"Bronx": "#2a78b5", "Brooklyn": "#d9822b", "Manhattan": "#3f9e5a", "Queens": "#9b59b6",
              "Staten Island": "#c0392b", "Premises": "#555555"}
    fig, ax = plt.subplots(figsize=(8, 4.8), dpi=150)
    for name, g in curve.groupby("group_name"):
        g = g[g.day <= 72 * 30.4375]
        label = "All boroughs" if name == "Premises" else name
        ax.step(g.day / 30.4375, g.survival, where="post", color=colors[name], lw=2.2 if name == "Premises" else 1.4,
                ls="--" if name == "Premises" else "-", label=label)
    ax.set_xlim(0, 72)
    ax.set_ylim(0, 1)
    ax.set_xticks(range(0, 73, 12))
    ax.set_xlabel("Months since the license was first issued")
    ax.set_ylabel("Share of licenses still running")
    ax.set_title("Premises licenses still running, by borough (Kaplan-Meier, delayed entry)", loc="left", fontsize=11)
    ax.grid(axis="y", color="#dddddd", lw=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout()
    path.parent.mkdir(exist_ok=True)
    fig.savefig(path)


if __name__ == "__main__":
    main()
