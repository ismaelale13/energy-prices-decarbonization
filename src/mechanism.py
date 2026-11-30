"""Mechanism analysis (H2 extension): which channels explain the emission decline?

Uses the main panel plus the extra LSEG fields (raw_mech_*.csv) and the
geographic revenue split (data/processed/geo_revenue.csv, from build_geo.py).
Each outcome is estimated with the baseline difference-in-differences model
(Post x High exposure, firm and year FE, SE clustered by firm) in the H1 sample
and in the industrial H2 sample. A joint pre-trend test (event study, reference
year 2019, pre-years 2016-2018) is reported for each outcome.
Extra checks: H1 split into sectors mostly outside vs. inside the EU ETS, and
H2 outcomes with firm-specific 2016-2019 trends removed and with sector x year FE.
Output: output/tables/mech_did.csv, output/tables/mech_extra.csv
"""
import sys
import numpy as np, pandas as pd, pyfixest as pf
sys.path.insert(0, "src")
from sample import load_panel, main_sample, industry_sample

RAW = "data/raw/lseg"
EUROPE = {"Europe", "Rest of Europe", "Other European Countries", "Other Europe", "European Union", "Eurozone",
          "Western Europe", "Northern Europe", "Southern Europe", "Central Europe", "Eastern Europe", "Nordic", "Nordics",
          "Scandinavia", "Benelux", "DACH", "Iberia", "Central and Eastern Europe", "Continental Europe", "Rest of EU", "EU"}
EUROPE_COUNTRIES = {"Germany", "United Kingdom", "UK", "France", "Italy", "Switzerland", "Sweden", "Spain", "Denmark",
                    "Poland", "Finland", "Norway", "Belgium", "Netherlands", "Austria", "Ireland", "Portugal", "Greece",
                    "Czech Republic", "Hungary", "Romania", "Luxembourg", "Slovakia", "Slovenia", "Croatia", "Bulgaria",
                    "Estonia", "Latvia", "Lithuania", "Cyprus", "Malta", "Iceland", "Serbia", "Jersey", "Guernsey",
                    "Isle of Man", "Monaco", "Liechtenstein", "Great Britain", "The Netherlands", "Czechia"}
NON_EUROPE_WORDS = ["America", "United States", "USA", "U.S.", "Canada", "Mexico", "Brazil", "China", "Japan", "Asia",
                    "Australia", "India", "Africa", "Middle East", "Korea", "Pacific", "Latin", "Russia", "Turkey",
                    "Singapore", "Hong Kong", "Taiwan", "Oceania", "Argentina", "Chile", "Indonesia", "Saudi", "Emirates"]


def load_mech(name):
    d = pd.read_csv(f"{RAW}/raw_mech_{name}.csv")
    d["date"] = pd.to_datetime(d["date"], errors="coerce"); d = d.dropna(subset=["date"])
    d["fyear"] = d["date"].dt.year - (d["date"].dt.month <= 5).astype(int)
    d["value"] = pd.to_numeric(d["value"], errors="coerce")
    d = d.dropna(subset=["value"]).sort_values("date").drop_duplicates(["ric", "fyear"], keep="last")
    return d[["ric", "fyear", "value"]].rename(columns={"value": name})


def europe_share():
    g = pd.read_csv("data/processed/geo_revenue.csv")
    def cls(s):
        s = str(s).strip()
        if s in EUROPE or s in EUROPE_COUNTRIES: return "eu"
        if any(w.lower() in s.lower() for w in NON_EUROPE_WORDS): return "non"
        return "unk"
    g["cls"] = g.segment.map(cls)
    g = g[g.value > 0]
    t = g.pivot_table(index=["ric", "fyear"], columns="cls", values="value", aggfunc="sum").fillna(0)
    for c in ["eu", "non", "unk"]:
        if c not in t: t[c] = 0
    tot = t.eu + t.non + t.unk
    ok = (t.unk / tot) <= 0.10                      # keep firm-years where >=90% of revenue is classified
    return (t.eu / (t.eu + t.non)).where(ok).rename("europe_share").reset_index()


def add_outcomes(p):
    for n in ["electricity_purchased", "renew_energy_purchased", "scope3_total", "cost_of_revenue",
              "employees", "capex", "ppe_net"]:
        p = p.merge(load_mech(n), on=["ric", "fyear"], how="left")
    p = p.merge(europe_share(), on=["ric", "fyear"], how="left")
    pos = lambda x: x.where(x > 0)
    E, C = pos(p.energy_use_total), pos(p.scope12_total)
    p["ln_energy"] = np.log(E)
    p["ln_energy_int"] = np.log(E / pos(p.revenue))                    # energy per revenue (efficiency)
    p["ln_carbon_per_energy"] = np.log(C / E)                           # emissions per unit of energy (fuel mix)
    p["ln_scope1"], p["ln_scope2"] = np.log(pos(p.scope1)), np.log(pos(p.scope2))
    p["scope2_share"] = (p.scope2 / C).where((p.scope2 / C).between(0, 1))
    p["elec_share"] = (p.electricity_purchased / E).where((p.electricity_purchased / E).between(0, 1.05))
    p["renew_share_elec"] = (p.renew_energy_purchased / pos(p.electricity_purchased)).where(
        (p.renew_energy_purchased / pos(p.electricity_purchased)).between(0, 1.05))
    p["ln_scope3"] = np.log(pos(p.scope3_total))
    p["ln_scope3_rel"] = np.log(pos(p.scope3_total) / C)                # value-chain vs own emissions
    p["cogs_share"] = (p.cost_of_revenue / pos(p.revenue)).where((p.cost_of_revenue / pos(p.revenue)).between(0, 1.5))
    p["ln_employees"] = np.log(pos(p.employees))
    p["ln_capex"] = np.log(pos(p.capex.abs()))
    p["ln_ppe"] = np.log(pos(p.ppe_net))
    if "real_revenue" in p:
        p["ln_energy_real_int"] = np.log(E / pos(p.real_revenue))
    return p


def did(df, y):
    d = df.dropna(subset=[y]).copy()
    d = d[d.groupby("ric").fyear.transform(lambda s: (s < 2022).any() & (s >= 2022).any())]
    if d.ric.nunique() < 30: return None
    d["treat"] = d.post * d.high_exposure
    r = pf.feols(f"{y} ~ treat | ric + fyear", data=d, vcov={"CRV1": "ric"}).tidy().loc["treat"]
    # joint pre-trend test 2016-2018 (reference 2019)
    for t in range(2016, 2025):
        d[f"e{t}"] = ((d.fyear == t) & (d.high_exposure == 1)).astype(int)
    terms = " + ".join(f"e{t}" for t in range(2016, 2025) if t != 2019)
    es = pf.feols(f"{y} ~ {terms} | ric + fyear", data=d, vcov={"CRV1": "ric"})
    try:
        w = es.wald_test(R=np.eye(len(es.coef()))[:3], q=np.zeros(3))
        pre_p = float(w["pvalue"]) if isinstance(w, (pd.Series, dict)) else float(np.asarray(w)[-1])
    except Exception:
        pre_p = np.nan
    return {"coef": r["Estimate"], "se": r["Std. Error"], "p": r["Pr(>|t|)"], "pre_p": pre_p,
            "firms": d.ric.nunique(), "N": len(d)}


OUTCOMES = [
    ("ln_ci", "Log carbon intensity (reference)"),
    ("ln_energy_int", "Log energy use per revenue"),
    ("ln_carbon_per_energy", "Log emissions per unit of energy"),
    ("ln_energy", "Log energy use"),
    ("ln_scope1", "Log Scope 1 emissions"),
    ("ln_scope2", "Log Scope 2 emissions"),
    ("scope2_share", "Scope 2 share of Scope 1+2"),
    ("elec_share", "Purchased electricity share of energy use"),
    ("renew_share_elec", "Renewable share of purchased electricity"),
    ("ln_scope3", "Log Scope 3 emissions"),
    ("ln_scope3_rel", "Log Scope 3 relative to Scope 1+2"),
    ("cogs_share", "Cost of revenue / revenue"),
    ("ln_employees", "Log employees"),
    ("ln_capex", "Log capital expenditure"),
    ("ln_ppe", "Log net property, plant and equipment"),
    ("europe_share", "Revenue share in Europe"),
]

def detrended(df, y):
    """Remove each firm's linear 2016-2019 trend (>= 3 pre years), then run the baseline DiD."""
    d = df.dropna(subset=[y]).copy()
    pre = d[d.fyear.between(2016, 2019)]
    cnt = pre.groupby("ric").fyear.nunique()
    keep = cnt[cnt >= 3].index
    coef = {r: np.polyfit(g.fyear, g[y], 1) for r, g in pre[pre.ric.isin(keep)].groupby("ric")}
    d = d[d.ric.isin(keep)]
    d[y + "_dt"] = d[y] - np.array([coef[r][0] * t + coef[r][1] for r, t in zip(d.ric, d.fyear)])
    return did(d, y + "_dt")


def sector_year(df, y):
    d = df.dropna(subset=[y]).copy()
    d["treat"] = d.post * d.high_exposure
    d["sy"] = d.nace2.astype(str) + "_" + d.fyear.astype(str)
    r = pf.feols(f"{y} ~ treat | ric + sy", data=d, vcov={"CRV1": "ric"}).tidy().loc["treat"]
    return {"coef": r["Estimate"], "se": r["Std. Error"], "p": r["Pr(>|t|)"], "firms": d.ric.nunique(), "N": len(d)}


def extra(p):
    rows = []
    m, h = main_sample(p), industry_sample(p)
    n2 = pd.to_numeric(m.nace2, errors="coerce")
    ets = n2.between(5, 39) | (n2 == 51)          # industry and aviation: mostly covered by the EU ETS
    for lab, s in [("H1, sectors mostly outside EU ETS", m[~ets]), ("H1, ETS-type sectors", m[ets])]:
        for y in ["ln_ci", "ln_energy_int"]:
            rows.append({"spec": lab, "outcome": y, **did(s, y)})
    for y in ["ln_energy_real_int", "ln_carbon_per_energy", "ln_energy", "ln_employees", "cogs_share",
              "ln_real_revenue", "ln_real_ci"]:
        rows.append({"spec": "H2, firm-specific trends", "outcome": y, **detrended(h, y)})
        rows.append({"spec": "H2, sector x year FE", "outcome": y, **sector_year(h, y)})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    p = add_outcomes(load_panel())
    rows = []
    for sname, s in [("H1 sample", main_sample(p)), ("H2 industrial", industry_sample(p))]:
        outs = OUTCOMES + ([("ln_energy_real_int", "Log energy use per real revenue")] if sname.startswith("H2") else [])
        for y, lab in outs:
            r = did(s, y)
            if r: rows.append({"sample": sname, "outcome": y, "label": lab, **r})
    t = pd.DataFrame(rows)
    t.to_csv("output/tables/mech_did.csv", index=False)
    x = extra(p)
    x.to_csv("output/tables/mech_extra.csv", index=False)
    pd.set_option("display.width", 200)
    print(t.round(3).to_string(index=False)); print(x.round(3).to_string(index=False))
