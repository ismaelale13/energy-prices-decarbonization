"""LSEG download of geographic segment data (revenue by region), used to check
whether production moved out of Europe after the 2022 shock.

Same universe and settings as download_lseg.py. Candidate codes are tested on
a few firms first; codes that return data are downloaded for all firms.
Run from the repository root with LSEG Workspace open:
    python src/download_lseg_geo.py
Output: data/raw/lseg/raw_geo_*.csv and data/raw/lseg/geo_field_check.csv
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
CHUNK = 50

# Segment fields: each returns one row per firm, year and region.
SEGMENT = {
    "geo_revenue":   ["TR.BGS.GeoTotalRevenue", "TR.GeoSegmentRevenue"],
    "geo_op_income": ["TR.BGS.GeoOpIncome", "TR.BGS.GeoOperatingIncome"],
    "geo_assets":    ["TR.BGS.GeoTotAssets", "TR.BGS.GeoTotalAssets"],
}
# Simple firm-level fields (one value per firm and year).
SIMPLE = {
    "foreign_sales_pct": ["TR.ForeignSalesPct", "TR.F.ForeignSalesPct"],
}


def chunks(lst, n):
    for i in range(0, len(lst), n):
        yield lst[i:i + n]


def get(universe, fields):
    for _ in range(3):
        try:
            return ld.get_data(universe=universe, fields=fields, parameters=PARAMS)
        except Exception as e:
            print(f"    retry: {str(e)[:80]}"); time.sleep(5)
    return None


def main():
    ld.open_session(app_key=getpass.getpass("LSEG App Key (hidden): ").strip())
    cons = ld.get_data(universe="0#.STOXX(2021-12-31)", fields=["TR.RIC"])
    rics = cons.iloc[:, 0].dropna().astype(str).unique().tolist()
    print(f"Firms: {len(rics)}")
    test = rics[:20]
    report = []
    for name, codes in {**SEGMENT, **SIMPLE}.items():
        seg = name in SEGMENT
        used = None
        for code in codes:
            fields = [code, code + ".segmentName", code + ".date"] if seg else [code, code + ".date"]
            try:
                t = ld.get_data(universe=test, fields=fields, parameters=PARAMS)
                n = t.iloc[:, 1].notna().sum()
            except Exception as e:
                n = 0; print(f"  {name}: {code} failed ({str(e)[:60]})")
            if n > 0:
                used = (code, fields); break
        if used is None:
            print(f"  {name}: no working code"); report.append((name, "", 0)); continue
        code, fields = used
        parts = [p for p in (get(c, fields) for c in chunks(rics, CHUNK)) if p is not None]
        df = pd.concat(parts)
        df.columns = ["ric", "value", "segment", "date"] if seg else ["ric", "value", "date"]
        df["year"] = pd.to_datetime(df["date"], errors="coerce").dt.year
        df.to_csv(OUT / f"raw_geo_{name}.csv", index=False)
        k = df.dropna(subset=["value"]).ric.nunique()
        print(f"  {name}: {code} -> {k} firms, {len(df)} rows")
        report.append((name, code, k))
    pd.DataFrame(report, columns=["name", "code", "firms_with_data"]).to_csv(OUT / "geo_field_check.csv", index=False)
    ld.close_session()
    print("Done. See data/raw/lseg/geo_field_check.csv")


if __name__ == "__main__":
    main()
