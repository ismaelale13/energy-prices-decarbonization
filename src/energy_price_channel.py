"""Energy price channel: does the effect grow with the country-level rise in
industrial energy prices?

The EU ETS carbon price is the same in all EU/EEA countries, but industrial gas
and electricity prices rose by different amounts. If the effect is stronger
where energy prices rose more, this points to the energy price channel.
Prices: Eurostat nrg_pc_203 (gas, 100,000-999,999 GJ) and nrg_pc_205
(electricity, 20,000-69,999 MWh), excl. VAT and recoverable taxes, EUR.
Change = log(mean 2022) - log(mean 2019). UK and Switzerland are not covered.
Output: output/tables/energy_price_channel.csv
"""
import sys
import numpy as np, pandas as pd, pyfixest as pf
sys.path.insert(0, "src")
from sample import load_panel, main_sample, industry_sample

CMAP = {"Austria":"AT","Belgium":"BE","Cyprus":"CY","Czech Republic":"CZ","Denmark":"DK","Finland":"FI","France":"FR",
        "Germany":"DE","Greece":"EL","Hungary":"HU","Ireland":"IE","Italy":"IT","Luxembourg":"LU","Netherlands":"NL",
        "Norway":"NO","Poland":"PL","Portugal":"PT","Spain":"ES","Sweden":"SE"}


def price_change(code, band):
    d = pd.read_csv(f"data/raw/eurostat/raw_nrg_pc_{code}.csv")
    d = d[(d.nrg_cons == band) & (d.unit == "KWH") & (d.tax == "X_VAT") & (d.currency == "EUR")]
    d = d.rename(columns={"geo\\TIME_PERIOD": "geo"}).set_index("geo")
    d = d[[c for c in d.columns if c[:4].isdigit()]].apply(pd.to_numeric, errors="coerce")
    return np.log(d[["2022-S1", "2022-S2"]].mean(axis=1) / d[["2019-S1", "2019-S2"]].mean(axis=1))


def build():
    gas = price_change("203", "GJ100000-999999").rename("d_gas")
    ele = price_change("205", "MWH20000-69999").rename("d_elec")
    pr = pd.concat([gas, ele], axis=1)
    pr["d_energy"] = pr[["d_gas", "d_elec"]].mean(axis=1)   # elec only where gas is missing
    return pr


def run(df, pr, y, var):
    d = df.copy()
    d["geo"] = d.country.map(CMAP)
    d = d.merge(pr[[var]], left_on="geo", right_index=True, how="inner").dropna(subset=[y, var])
    d["dp"] = (d[var] - d.drop_duplicates("ric")[var].mean()) / d.drop_duplicates("ric")[var].std()
    d["treat"] = d.post * d.high_exposure
    d["treat_dp"] = d.treat * d.dp
    d["cy"] = d.geo + "_" + d.fyear.astype(str)
    r = pf.feols(f"{y} ~ treat + treat_dp | ric + cy", data=d, vcov={"CRV1": "ric"}).tidy()
    return {"outcome": y, "price": var, "coef_treat": r.loc["treat", "Estimate"], "p_treat": r.loc["treat", "Pr(>|t|)"],
            "coef_interaction": r.loc["treat_dp", "Estimate"], "se_interaction": r.loc["treat_dp", "Std. Error"],
            "p_interaction": r.loc["treat_dp", "Pr(>|t|)"], "firms": d.ric.nunique(), "countries": d.geo.nunique(), "N": len(d)}


if __name__ == "__main__":
    pr = build()
    p = load_panel()
    rows = []
    for sname, s in [("H1 sample", main_sample(p)), ("H2 industrial", industry_sample(p))]:
        for y in (["ln_ci", "ln_emissions"] if sname.startswith("H1") else ["ln_ci", "ln_emissions", "ln_real_ci"]):
            if y == "ln_emissions" and y not in s:
                s = s.assign(ln_emissions=np.log(s.scope12_total.where(s.scope12_total > 0)))
            for var in ["d_energy", "d_gas", "d_elec"]:
                rows.append({"sample": sname, **run(s, pr, y, var)})
    t = pd.DataFrame(rows)
    t.to_csv("output/tables/energy_price_channel.csv", index=False)
    pd.set_option("display.width", 220); print(t.round(3).to_string(index=False))
