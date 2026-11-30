"""Additional LSEG download for the mechanism analysis (H2 extension).

Same universe and settings as download_lseg.py. Several field codes are
candidates: each one is first tested on a small set of firms, and only codes
that return data are downloaded for all firms.
Run from the repository root with LSEG Workspace open:
    python src/download_lseg_mechanism.py
Output: data/raw/lseg/raw_mech_*.csv and data/raw/lseg/mech_field_check.csv
(NOT committed: LSEG licence forbids redistribution)
"""
import time, warnings
import getpass
from pathlib import Path
import pandas as pd
import lseg.data as ld
warnings.filterwarnings("ignore")

OUT = Path("data/raw/lseg"); OUT.mkdir(parents=True, exist_ok=True)
PARAMS = {"SDate": "2015-01-01", "EDate": "2025-12-31", "Frq": "FY", "Curn": "EUR"}
CHUNK = 100

# name -> list of candidate field codes (first one that works is used)
CANDIDATES = {
    # outsourcing / value chain
    "scope3_total":        ["TR.CO2IndirectScope3"],
    "scope3_upstream":     ["TR.UpstreamScope3", "TR.CO2IndirectScope3Upstream", "TR.Scope3UpstreamTotal"],
    "scope3_purchased_goods": ["TR.UpstreamScope3PurchasedGoodsServices", "TR.Scope3PurchasedGoodsAndServices"],
    "cost_of_revenue":     ["TR.CostofRevenueTotal", "TR.CostOfRevenue"],
    # energy mix and own production
    "energy_produced":     ["TR.EnergyProducedDirect"],
    "renew_energy_purchased": ["TR.RenewEnergyPurchased"],
    "renew_energy_produced":  ["TR.RenewEnergyProduced"],
    "renew_energy_ratio":  ["TR.RenewEnergyUseRatio"],
    "electricity_purchased": ["TR.ElectricityPurchased"],
    "electricity_produced":  ["TR.ElectricityProduced"],
    # real activity, relocation, investment
    "employees":           ["TR.Employees", "TR.CompanyNumEmploy"],
    "capex":               ["TR.CapitalExpenditures", "TR.CapitalExpenditureActual", "TR.CapexActual"],
    "ppe_net":             ["TR.PPENetTotal", "TR.PropertyPlantEquipmentTotalNet"],
    "env_expenditures":    ["TR.EnvExpenditures", "TR.EnvironmentalExpenditures"],
    "env_rd":              ["TR.EnvRD", "TR.EnvironmentalRD"],
    "rd_expense":          ["TR.ResearchAndDevelopment", "TR.RnD"],
}


def chunks(lst, n):
    for i in range(0, len(lst), n):
        yield lst[i:i + n]


def fetch(rics, code):
    parts = []
    for c in chunks(rics, CHUNK):
        for _ in range(3):
            try:
                parts.append(ld.get_data(universe=c, fields=[code, code + ".date"], parameters=PARAMS)); break
            except Exception as e:
                print(f"    retry {code}: {str(e)[:80]}"); time.sleep(5)
    df = pd.concat(parts); df.columns = ["ric", "value", "date"]
    df["year"] = pd.to_datetime(df["date"], errors="coerce").dt.year
    return df


def main():
    ld.open_session(app_key=getpass.getpass("LSEG App Key (hidden): ").strip())
    cons = ld.get_data(universe="0#.STOXX(2021-12-31)", fields=["TR.RIC"])
    rics = cons.iloc[:, 0].dropna().astype(str).unique().tolist()
    print(f"Firms: {len(rics)}")
    test = rics[:40]
    report = []
    for name, codes in CANDIDATES.items():
        used = None
        for code in codes:
            try:
                t = ld.get_data(universe=test, fields=[code, code + ".date"], parameters=PARAMS)
                n = t.iloc[:, 1].notna().sum()
            except Exception as e:
                n = 0; print(f"  {name}: {code} failed ({str(e)[:60]})")
            if n > 0:
                used = code; break
        if used is None:
            print(f"  {name}: no working code"); report.append((name, "", 0)); continue
        df = fetch(rics, used)
        df.to_csv(OUT / f"raw_mech_{name}.csv", index=False)
        k = df.dropna(subset=["value"]).ric.nunique()
        print(f"  {name}: {used} -> {k} firms")
        report.append((name, used, k))
    pd.DataFrame(report, columns=["name", "code", "firms_with_data"]).to_csv(OUT / "mech_field_check.csv", index=False)
    ld.close_session()
    print("Done. See data/raw/lseg/mech_field_check.csv")


if __name__ == "__main__":
    main()
