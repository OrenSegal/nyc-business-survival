"""Read the marts, cross-check the SQL survival curves with lifelines, run the pre-registered
checks and the complaints test, and write analysis/results.md.

    uv run python analysis/analyze.py            # full run, writes results.md and the chart
    uv run python analysis/analyze.py --check    # CI: cross-check only, writes nothing
"""

import argparse
import json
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


def check_mantel_haenszel():
    """Identities the estimator must meet. One stratum: the crude risk ratio, with the usual
    log variance 1/a - 1/n1 + 1/c - 1/n0. Two strata, each with risk ratio 2 but different base
    risks and exposure mixes (so the crude ratio is not 2): exactly 2."""
    def table(stratum, n1, a, n0, c):
        return [(stratum, True, i < a) for i in range(n1)] + [(stratum, False, i < c) for i in range(n0)]
    one = pd.DataFrame(table("s", 200, 50, 300, 30), columns=["stratum", "x", "y"])
    rr, lo, hi = mantel_haenszel(one, "x", "y")
    se = math.sqrt(1 / 50 - 1 / 200 + 1 / 30 - 1 / 300)
    assert abs(rr - (50 / 200) / (30 / 300)) < 1e-12 and abs(math.log(hi / rr) - Z * se) < 1e-12
    two = pd.DataFrame(table("s1", 100, 40, 400, 80) + table("s2", 400, 40, 100, 5), columns=["stratum", "x", "y"])
    crude = two[two.x].y.mean() / two[~two.x].y.mean()
    assert abs(mantel_haenszel(two, "x", "y")[0] - 2) < 1e-12 and abs(crude - 2) > 0.1


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    p.add_argument("--db", default=str(ROOT / "survival.duckdb"))
    a = p.parse_args()
    check_mantel_haenszel()

    con = duckdb.connect(a.db, read_only=True)
    con.sql("install spatial; load spatial")  # NTA polygons for the site map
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
    pulled, source = con.sql("select max(pulled_on), max(source_updated_on) from main_intermediate.int_license_spells").fetchall()[0]
    out += [f"City license file last updated {source}, the date running licenses are censored at; pulled {pulled}. "
            "311 exposure window 2023.", ""]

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
    # 2. drop rows whose end date is the source's update date because the real one is unknown
    clean = prem[~prem.end_date_imputed]
    c36 = km_at(clean)[36]
    out.append(f"- Without the {prem.end_date_imputed.sum():,} ended Premises licenses that have no real end date: "
               f"36-month survival {pct(c36[0])} ({pct(c36[1])} to {pct(c36[2])}).")
    for b, g in clean[clean.has_valid_borough].groupby("borough"):
        out.append(f"  - {b}: {pct(km_at(g)[36][0])} (primary {pct(row('borough', b, 36).survival)})")

    # Deviation: the pre-registered event definition counted category conversions as closures.
    conv = prem.is_category_conversion
    as_registered = prem.assign(is_event=prem.is_event | conv)
    # Check the real expiration, not end_date (which the conversion flag resets to the censor date).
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

    dose = [{"complaints": str(d), "licenses": int(len(g)), "ended": float(g.ended_in_window.mean())}
            for d, g in lm.groupby("dose", observed=True)]
    export_site(con, naive, source, {
        "pulled_on": str(pulled), "source_updated_on": str(source), "staged": int(staged), "spells": int(len(spells)),
        "naive_36": naive_36, "business_36": b36, "no_imputed_36": c36, "n_imputed": int(prem.end_date_imputed.sum()),
        "check": check_lines[0],
        "deviation": {"conversions": int(conv.sum()), "all_registered": reg_all[0], "electronics_registered": reg_elec[0], "flips": flips},
        "complaints": {"cohort": int(len(lm)), "exposed": int(lm.is_exposed.sum()), "placebo_exposed": int(lm.is_placebo_exposed.sum()),
                       "risk_exposed": float(exp_risk), "risk_unexposed": float(unexp_risk),
                       "rr": [rr, lo, hi], "placebo_rr": [prr, plo, phi], "rr_no_imputed": [rr2, lo2, hi2],
                       "rule": [bool(c1), bool(c2), bool(c3)], "verdict": verdict, "dose": dose},
    })
    (ROOT / "analysis" / "results.md").write_text("\n".join(out) + "\n")
    chart(con, ROOT / "charts" / "survival_by_borough.png")
    print("wrote analysis/results.md and charts/survival_by_borough.png")


MIN_CELL = 150  # same as dbt var min_segment_licenses: nothing smaller is published


def og_card(data: dict, out: Path):
    """The 1200x630 link-preview image: the headline and the two curves, from the same data."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    bg, ink, muted, blue = "#f9f8f5", "#1f1d19", "#8a857a", "#2e4fd9"
    fig = plt.figure(figsize=(12, 6.3), dpi=100, facecolor=bg)
    s36 = next(r["s36"] for r in data["all"] if r["name"] == "Premises")
    fig.text(.06, .82, f"About {round(s36 * 100)} in 100 NYC premises licenses", fontsize=34, weight="bold", color=ink)
    fig.text(.06, .73, "are still active three years after issue", fontsize=34, weight="bold", color=ink)
    fig.text(.06, .64, f"A naive count says {data['facts']['naive_36'] * 100:.0f}%. Survival by borough, license type and neighborhood.",
             fontsize=17, color=muted)
    ax = fig.add_axes([.06, .1, .88, .46], facecolor=bg)
    for key, col, label in (("naive", muted, "Ignoring deleted records"), ("Premises", blue, "Corrected")):
        pts = data["curves"][key]
        ax.step([p[0] for p in pts], [p[1] for p in pts], where="post", color=col, lw=3.5)
        ax.text(pts[-1][0] + 1, pts[-1][1], label, color=ink, fontsize=15, va="center")
    ax.set(xlim=(0, 90), ylim=(0, 1.02))
    ax.axis("off")
    fig.savefig(out, facecolor=bg)
    plt.close(fig)


def export_site(con, naive: pd.DataFrame, source, facts: dict):
    """Aggregates only, for site/ and the Scouted feed. No license rows, no cell under MIN_CELL."""
    summ = con.sql("select * from main_marts.mart_survival_summary").df()
    curve = con.sql("select * from main_marts.mart_survival_curve").df()
    f = con.sql("""select f.*, i.industry, l.borough, l.nta2020, l.nta2020_name, m.scouted_slug
                   from main_marts.fct_license_spells f
                   join main_marts.dim_industry i using (industry_key)
                   join main_marts.dim_location l using (location_key)
                   left join main.scouted_neighborhoods m on m.nta2020 = l.nta2020
                   where f.license_type = 'Premises'""").df()
    running = ~f.is_event

    def counts(col, name):
        g = f[f[col] == name]
        return int(len(g)), int(running[g.index].sum())

    # f holds premises only; the "all" rows cover Individual licenses too
    by_type = {t: (n, run) for t, n, run in con.sql(
        "select license_type, count(*), count(*) filter (where not is_event) from main_marts.fct_license_spells group by 1").fetchall()}

    col_of = {"borough": "borough", "industry": "industry", "nta2020": "nta2020",
              "scouted_neighborhood": "scouted_slug", "industry_borough": None}

    def groups(gt):
        rows = []
        for gn, g in summ[summ.group_type == gt].groupby("group_name"):
            h = {int(r.months): r for r in g.itertuples()}
            if gt == "industry_borough":
                ind, bor = gn.split(" | ")
                sub = f[(f.industry == ind) & (f.borough == bor)]
                n, run = int(len(sub)), int(running[sub.index].sum())
            elif gt == "all":
                n, run = by_type[gn]
            else:
                n, run = counts(col_of[gt], gn)
            assert n >= MIN_CELL, f"{gt} {gn} has {n} licenses, under the publishing floor"
            num = lambda v: None if pd.isna(v) else round(float(v), 4)
            rows.append({"name": gn, "licenses": n, "running": run,
                         "s12": num(h[12].survival), "s36": num(h[36].survival),
                         "lo36": num(h[36].ci_low), "hi36": num(h[36].ci_high), "s60": num(h[60].survival),
                         "high_loss": bool(h[36].is_high_loss) if not pd.isna(h[36].is_high_loss) else False})
        return rows

    def monthly(gt, gn):
        c = curve[(curve.group_type == gt) & (curve.group_name == gn)].sort_values("day")
        last = int(c.last_exit_day.iloc[0])
        pts = []
        for m in range(0, 73):
            d = round(m * 30.4375)
            if d > last:
                break
            prev = c[c.day <= d]
            if prev.empty:
                pts.append([m, 1.0, None, None])
            else:
                r = prev.iloc[-1]
                pts.append([m, round(float(r.survival), 4),
                            None if pd.isna(r.ci_low) else round(float(r.ci_low), 4),
                            None if pd.isna(r.ci_high) else round(float(r.ci_high), 4)])
        return pts

    kmf = KaplanMeierFitter().fit(naive.exit_day, naive.is_event.astype(bool))
    naive_curve = [[m, round(float(kmf.survival_function_at_times(round(m * 30.4375)).iloc[0]), 4), None, None]
                   for m in range(0, 73)]

    industries = groups("industry")
    bench = next(r["s36"] for r in groups("all") if r["name"] == "Premises")
    segments = groups("industry_borough")
    for r in segments:  # exploratory: the pre-registered flag covers industries and boroughs only
        r["high_loss"] = r["hi36"] is not None and r["hi36"] < bench
    data = {
        "facts": facts,
        "all": groups("all"),
        "boroughs": groups("borough"),
        "industries": industries,
        "segments": segments,
        "nta": groups("nta2020"),
        "qa": con.sql("select source, rule, action, rows_caught from main_quarantine.qa_summary order by rows_caught desc").df().to_dict("records"),
        "curves": {"Premises": monthly("all", "Premises"), "naive": naive_curve,
                   **{f"borough:{b}": monthly("borough", b) for b in summ[summ.group_type == "borough"].group_name.unique()},
                   **{f"industry:{i['name']}": monthly("industry", i["name"]) for i in industries}},
    }
    assert sum(r["licenses"] for r in data["all"]) == facts["spells"], "the license types must add up to every license"
    names = dict(con.sql("select nta2020, nta_name from main_staging.stg_dcp__nta2020").fetchall())
    for r in data["nta"]:
        r["label"] = names.get(r["name"], r["name"])
    run_results = ROOT / "target" / "run_results.json"
    if run_results.exists():
        res = json.loads(run_results.read_text())["results"]
        data["facts"]["dbt"] = {"tests_passed": sum(1 for r in res if r["unique_id"].startswith(("test.", "unit_test.")) and r["status"] == "pass"),
                                "nodes": len(res)}
    site = ROOT / "site" / "data"
    site.mkdir(parents=True, exist_ok=True)
    prev = site / "site.json"
    if prev.exists():  # blocks other scripts own (forecast.py runs only where the ledger lives)
        data |= {k: v for k, v in json.loads(prev.read_text()).items() if k in ("forecast",)}
    (site / "site.json").write_text(json.dumps(data, separators=(",", ":"), default=float))
    og_card(data, ROOT / "site" / "og.png")
    geo = con.sql("""select nta2020, nta_name, borough, ST_AsGeoJSON(ST_ReducePrecision(ST_SimplifyPreserveTopology(
                         ST_GeomFromGeoJSON(geom_geojson), 0.0004), 0.00001)) as g
                     from main_staging.stg_dcp__nta2020""").fetchall()
    (site / "nta2020.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"code": c, "name": n, "borough": b}, "geometry": json.loads(g)} for c, n, b, g in geo]},
        separators=(",", ":")))

    # Scouted feed: one row per Scouted neighborhood with enough licenses, joinable on neighborhoods.slug.
    feed = [{"scouted_slug": r["name"], "premises_licenses": r["licenses"], "running_now": r["running"],
             "survival_12m": r["s12"], "survival_36m": r["s36"], "ci_low_36m": r["lo36"], "ci_high_36m": r["hi36"],
             "survival_60m": r["s60"]} for r in groups("scouted_neighborhood")]
    out = ROOT / "exports" / "scouted"
    out.mkdir(parents=True, exist_ok=True)
    (out / "neighborhood_business_survival.json").write_text(json.dumps({
        "as_of": str(source), "city_id": "nyc",
        "source": "NYC DCWP Issued Licenses (w7w3-xahh), 2020 NTAs (9nt8-h7nd); github.com/OrenSegal/nyc-business-survival",
        "method": "Kaplan-Meier with delayed entry from 2022-12-30; premises licenses; 95% log-log Greenwood intervals",
        "min_licenses": MIN_CELL, "rows": feed}, indent=1))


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
